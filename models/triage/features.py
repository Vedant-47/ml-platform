"""The one definition of the model's inputs, shared by training and serving.

Left out on purpose:
- IP addresses, ports, times and TCP sequence numbers: they identify the capture, not the attack.
- TTL fields (sttl, dttl, ct_state_ttl): they reflect how the testbed was wired.
"""
import math

import numpy as np

NUMERIC = [
    "dur", "sbytes", "dbytes", "sloss", "dloss", "Sload", "Dload", "Spkts", "Dpkts",
    "swin", "dwin", "smeansz", "dmeansz", "trans_depth", "res_bdy_len", "Sjit", "Djit",
    "Sintpkt", "Dintpkt", "tcprtt", "synack", "ackdat", "is_sm_ips_ports",
    "ct_flw_http_mthd", "is_ftp_login", "ct_ftp_cmd", "ct_srv_src", "ct_srv_dst",
    "ct_dst_ltm", "ct_src_ltm", "ct_src_dport_ltm", "ct_dst_sport_ltm", "ct_dst_src_ltm",
]
# Unknown values become -1, so a new protocol never breaks serving.
CATEGORIES = {
    "proto": ["tcp", "udp", "unas", "arp", "ospf", "icmp", "sctp"],
    "state": ["FIN", "CON", "INT", "REQ", "RST", "ECO", "ACC", "CLO", "PAR", "URN"],
    "service": ["-", "dns", "http", "ftp-data", "smtp", "ftp", "ssh", "pop3", "dhcp", "ssl",
                "snmp", "radius", "irc"],
}
FEATURES = NUMERIC + list(CATEGORIES)


def encode(records: list[dict]) -> np.ndarray:
    """Turn alert records into the model's input. Missing or invalid numbers become 0."""
    out = np.zeros((len(records), len(FEATURES)), dtype=np.float32)
    for i, record in enumerate(records):
        for j, name in enumerate(NUMERIC):
            try:
                value = float(record.get(name) or 0)
            except (TypeError, ValueError):
                value = 0.0
            out[i, j] = value if math.isfinite(value) else 0.0
        for j, (name, known) in enumerate(CATEGORIES.items(), start=len(NUMERIC)):
            value = str(record.get(name) or "").strip()
            out[i, j] = known.index(value) if value in known else -1
    return out


def sql_select() -> str:
    """The same encoding as SQL, so training can read millions of rows cheaply."""
    parts = [
        f'case when isfinite(coalesce("{n}", 0)::double) then coalesce("{n}", 0)::float '
        f'else 0::float end as "{n}"'
        for n in NUMERIC
    ]
    for name, known in CATEGORIES.items():
        cases = " ".join(f"when '{v}' then {i}" for i, v in enumerate(known))
        parts.append(f'(case trim(coalesce("{name}", \'\')) {cases} else -1 end)::float as "{name}"')
    return ", ".join(parts)
