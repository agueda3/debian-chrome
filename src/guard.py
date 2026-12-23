"""Build one nftables output filter for the dedicated browser UID."""
from ipaddress import ip_address
import os
from pathlib import Path
import pwd
import subprocess
import sys

TABLE = "inet debian_chrome"


def rules(uid, resolv_conf, warp=False):
    yield f"destroy table {TABLE}"
    yield f"table {TABLE} {{"
    yield "  chain browser {"
    if warp:
        # No direct DNS, UDP, IPv6 or TCP. SOCKS5 resolves names on the proxy side.
        yield '    oifname "lo" ip daddr 127.0.0.1 tcp dport 40000 return'
        yield "    reject"
    else:
        yield from direct_rules(resolv_conf)
    yield "  }"
    # Kernel traffic without a socket UID must never enter the browser filter.
    yield "  chain output {"
    yield "    type filter hook output priority filter; policy accept;"
    yield f"    meta skuid {uid} jump browser"
    yield "  }"
    yield "}"


def direct_rules(resolv_conf):
    for line in resolv_conf.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "nameserver":
            try:
                address = ip_address(parts[1].split("%")[0])
            except ValueError:
                continue
            family = "ip" if address.version == 4 else "ip6"
            yield f"    {family} daddr {address} meta l4proto {{ tcp, udp }} th dport 53 return"
    yield '    oifname "lo" reject'
    yield ("    ip daddr { 0.0.0.0/8, 10.0.0.0/8, 100.64.0.0/10, 127.0.0.0/8, "
           "169.254.0.0/16, 172.16.0.0/12, 192.168.0.0/16, 198.18.0.0/15, "
           "224.0.0.0/4, 240.0.0.0/4 } reject")
    yield "    ip6 daddr { ::/128, ::1/128, fc00::/7, fe80::/10, ff00::/8 } reject"


if __name__ == "__main__":
    if sys.argv[1] == "clear":
        subprocess.run(["/usr/sbin/nft", "destroy", "table", "inet", "debian_chrome"], check=True)
    else:
        uid = pwd.getpwnam("dchrome").pw_uid
        if not uid:
            raise SystemExit("Refusing to filter UID 0")
        mode = {"yes": True, "no": False}[os.environ["WARP"]]
        dns = "" if mode else Path("/etc/resolv.conf").read_text()
        config = "\n".join(rules(uid, dns, mode)) + "\n"
        command = ["/usr/sbin/nft", "-f", "-"]
        if sys.argv[1] == "check":
            command.insert(1, "--check")
        subprocess.run(command, input=config, text=True, check=True)
