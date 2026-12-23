#!/bin/bash
# Called by the local Unix socket unit as root. No TCP listener or global SSH changes.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
dir=/run/debian-chrome-ssh
if [[ -e $dir || -L $dir ]]; then
    [[ -d $dir && ! -L $dir && $(stat -c %u:%g:%a "$dir") == 0:0:755 ]] || exit 1
else
    install -d -m 0755 "$dir"
fi
cd "$dir"
case ${1:-} in
    clean|prepare) rm -f host host.pub client client.pub known_hosts sshd_config ssh_config ;;
    *) exit 1 ;;
esac
if [[ $1 == clean ]]; then
    rmdir "$dir" 2>/dev/null || :
    exit 0
fi

login=dchrome-term
permit_root=no
if [[ -f /etc/debian-chrome/terminal-root ]]; then
    login=root
    permit_root=prohibit-password
fi
# Keys are scoped to this socket's lifetime. The desktop never receives the host key.
ssh-keygen -q -t ed25519 -N '' -C desktop-host -f host
ssh-keygen -q -t ed25519 -N '' -C desktop-client -f client
printf 'desktop-local %s\n' "$(<host.pub)" > known_hosts
chown dchrome-term:dchrome-term client
chmod 0600 client host
chmod 0644 client.pub known_hosts
cat > sshd_config <<EOF
HostKey $dir/host
AuthorizedKeysFile $dir/client.pub
AllowUsers $login
PermitRootLogin $permit_root
UsePAM yes
AuthenticationMethods publickey
PubkeyAuthentication yes
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitEmptyPasswords no
DisableForwarding yes
PermitUserRC no
PermitUserEnvironment no
PermitTTY yes
PrintMotd no
SetEnv DEBIAN_CHROME_SSH=1 LANG=C.UTF-8
EOF

cat > ssh_config <<EOF
Host desktop-local
    User $login
    ProxyCommand /usr/lib/systemd/systemd-ssh-proxy unix$dir/console.sock %p
    ProxyUseFdpass yes
    IdentityFile $dir/client
    IdentitiesOnly yes
    IdentityAgent none
    BatchMode yes
    StrictHostKeyChecking yes
    UserKnownHostsFile $dir/known_hosts
    GlobalKnownHostsFile /dev/null
    CheckHostIP no
    UpdateHostKeys no
    ConnectTimeout 12
EOF
chmod 0644 ssh_config
# Debian sshd needs its privilege separation directory even when ssh.service is stopped.
if [[ ! -d /run/sshd ]]; then install -d -m 0755 /run/sshd; fi
/usr/sbin/sshd -t -f "$dir/sshd_config"
