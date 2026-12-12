"""Built-in Cisco CCNA/CCNP lab exercise templates covering all 7 core acceptance domains."""

from __future__ import annotations

SAMPLE_EXERCISES: dict[str, dict[str, str]] = {
    "basic_lan": {
        "title": "Lab 01: Basic LAN Topology with SSH & HTTP/DNS Server",
        "text": """Title: Basic LAN Topology with SSH and Web/DNS Server
Objectives:
- Build a basic LAN with Cisco 2911 router R1, Catalyst 2960 switch S1, PC1, PC2, and Server1.
- Configure IPv4 addressing, default gateways, SSHv2 remote management, and HTTP/DNS services.
- Verify end-to-end connectivity between PC1, PC2, and Server1.

Devices:
- Routers: R1 (2911)
- Switches: S1 (2960-24TT)
- PCs: PC1, PC2
- Servers: Server1

Addressing Table:
| Device | Interface | IP Address | Subnet Mask | Default Gateway |
| R1 | GigabitEthernet0/0 | 192.168.10.1 | 255.255.255.0 | N/A |
| S1 | Vlan1 | 192.168.10.2 | 255.255.255.0 | 192.168.10.1 |
| PC1 | NIC | 192.168.10.10 | 255.255.255.0 | 192.168.10.1 |
| PC2 | NIC | 192.168.10.11 | 255.255.255.0 | 192.168.10.1 |
| Server1 | NIC | 192.168.10.20 | 255.255.255.0 | 192.168.10.1 |

Topology Connections:
- R1 G0/0 -- S1 G0/1
- PC1 Fa0 -- S1 Fa0/1
- PC2 Fa0 -- S1 Fa0/2
- Server1 Fa0 -- S1 Fa0/3

Configuration Requirements:
- Configure enable secret cisco and console password cisco on R1 and S1.
- Configure SSH username admin secret cisco123 with domain-name lab.local.
- Enable service password-encryption.
- Enable HTTP and DNS record www.packetlab.local -> 192.168.10.20 on Server1.
- Ping from PC1 to 192.168.10.20 and PC1 to 192.168.10.11.
""",
    },
    "vlan_trunking": {
        "title": "Lab 02: Multi-Switch VLANs, 802.1Q Trunking & Port Security",
        "text": """Title: Multi-Switch VLANs, 802.1Q Trunking and Port Security
Objectives:
- Create VLAN 10 (Sales), VLAN 20 (Engineering), and Native VLAN 99 (Management) on S1 and S2.
- Configure access ports with port security (maximum 2, violation restrict) and Rapid-PVST.
- Configure 802.1Q trunk between S1 and S2 carrying VLANs 10, 20, and 99.

Devices:
- Switches: S1 (2960-24TT), S2 (2960-24TT)
- PCs: PC1, PC2, PC3, PC4

VLANs:
- VLAN 10: Sales (192.168.10.0/24)
- VLAN 20: Engineering (192.168.20.0/24)
- VLAN 99: NativeMgmt (192.168.99.0/24)

Addressing Table:
| Device | Interface | IP Address | Subnet Mask | Default Gateway |
| S1 | Vlan99 | 192.168.99.2 | 255.255.255.0 | 192.168.99.1 |
| S2 | Vlan99 | 192.168.99.3 | 255.255.255.0 | 192.168.99.1 |
| PC1 | NIC | 192.168.10.10 | 255.255.255.0 | 192.168.10.1 |
| PC2 | NIC | 192.168.20.10 | 255.255.255.0 | 192.168.20.1 |
| PC3 | NIC | 192.168.10.11 | 255.255.255.0 | 192.168.10.1 |
| PC4 | NIC | 192.168.20.11 | 255.255.255.0 | 192.168.20.1 |

Connections:
- S1 G0/1 -- S2 G0/1
- PC1 Fa0 -- S1 Fa0/1
- PC2 Fa0 -- S1 Fa0/2
- PC3 Fa0 -- S2 Fa0/1
- PC4 Fa0 -- S2 Fa0/2

Instructions:
- Native VLAN 99 on trunk S1 G0/1 and S2 G0/1.
- S1 Fa0/1 -> VLAN 10
- S1 Fa0/2 -> VLAN 20
- S2 Fa0/1 -> VLAN 10
- S2 Fa0/2 -> VLAN 20
- Enable rapid-pvst and port-security maximum 2 violation restrict.
- Ping from PC1 to 192.168.10.11 and PC2 to 192.168.20.11.
""",
    },
    "inter_vlan": {
        "title": "Lab 03: Inter-VLAN Routing (Router-on-a-Stick)",
        "text": """Title: Inter-VLAN Routing using Router-on-a-Stick
Objectives:
- Configure VLAN 10 (Admin), VLAN 20 (Faculty), and VLAN 30 (Student) on S1.
- Configure 802.1Q trunk between R1 G0/0 and S1 G0/1.
- Configure Router-on-a-Stick subinterfaces on R1 G0/0.10, G0/0.20, and G0/0.30.
- Verify inter-VLAN connectivity across all three VLANs.

Devices:
- Routers: R1 (2911)
- Switches: S1 (2960-24TT)
- PCs: PC1, PC2, PC3

VLANs:
- VLAN 10: Admin (192.168.10.0/24)
- VLAN 20: Faculty (192.168.20.0/24)
- VLAN 30: Student (192.168.30.0/24)

Addressing Table:
| Device | Interface | IP Address | Subnet Mask | Default Gateway |
| R1 | G0/0.10 | 192.168.10.1 | 255.255.255.0 | N/A |
| R1 | G0/0.20 | 192.168.20.1 | 255.255.255.0 | N/A |
| R1 | G0/0.30 | 192.168.30.1 | 255.255.255.0 | N/A |
| PC1 | NIC | 192.168.10.10 | 255.255.255.0 | 192.168.10.1 |
| PC2 | NIC | 192.168.20.10 | 255.255.255.0 | 192.168.20.1 |
| PC3 | NIC | 192.168.30.10 | 255.255.255.0 | 192.168.30.1 |

Connections:
- R1 G0/0 -- S1 G0/1
- PC1 Fa0 -- S1 Fa0/1
- PC2 Fa0 -- S1 Fa0/2
- PC3 Fa0 -- S1 Fa0/3

Instructions:
- Configure router-on-a-stick on R1 G0/0 and trunk on S1 G0/1.
- S1 Fa0/1 -> VLAN 10
- S1 Fa0/2 -> VLAN 20
- S1 Fa0/3 -> VLAN 30
- Ping from PC1 to 192.168.20.10 and PC1 to 192.168.30.10.
""",
    },
    "static_routing": {
        "title": "Lab 04: Dual-Site WAN Static & Default Routing",
        "text": """Title: Dual-Site WAN Static and Default Routing
Objectives:
- Connect Branch1 (R1) and HQ (R2) over a Serial WAN link (10.0.0.0/30).
- Configure static route on R2 to reach 192.168.10.0/24 and default route on R1 to HQ.
- Verify end-to-end ping from PC1 to Server1.

Devices:
- Routers: R1 (2911), R2 (2911)
- Switches: S1 (2960-24TT), S2 (2960-24TT)
- PCs: PC1
- Servers: Server1

Addressing Table:
| Device | Interface | IP Address | Subnet Mask | Default Gateway |
| R1 | G0/0 | 192.168.10.1 | 255.255.255.0 | N/A |
| R1 | S0/0/0 | 10.0.0.1 | 255.255.255.252 | N/A |
| R2 | G0/0 | 192.168.20.1 | 255.255.255.0 | N/A |
| R2 | S0/0/0 | 10.0.0.2 | 255.255.255.252 | N/A |
| PC1 | NIC | 192.168.10.10 | 255.255.255.0 | 192.168.10.1 |
| Server1 | NIC | 192.168.20.20 | 255.255.255.0 | 192.168.20.1 |

Connections:
- R1 S0/0/0 (DCE) -- R2 S0/0/0
- R1 G0/0 -- S1 G0/1
- R2 G0/0 -- S2 G0/1
- PC1 Fa0 -- S1 Fa0/1
- Server1 Fa0 -- S2 Fa0/1

Routing:
- Default route on R1 via 10.0.0.2
- Static route on R2 to 192.168.10.0/24 via 10.0.0.1
- Ping from PC1 to 192.168.20.20.
""",
    },
    "ospf_routing": {
        "title": "Lab 05: Three-Router Single-Area OSPF Network",
        "text": """Title: Three-Router Single-Area OSPF Network
Objectives:
- Configure three Cisco 2911 routers (R1, R2, R3) running OSPF process 1 Area 0.
- Set explicit OSPF router-ids and passive LAN interfaces.
- Verify OSPF adjacency and full reachability between PC1, PC2, and PC3.

Devices:
- Routers: R1 (2911), R2 (2911), R3 (2911)
- Switches: S1 (2960-24TT), S2 (2960-24TT), S3 (2960-24TT)
- PCs: PC1, PC2, PC3

Addressing Table:
| Device | Interface | IP Address | Subnet Mask | Default Gateway |
| R1 | G0/0 | 192.168.1.1 | 255.255.255.0 | N/A |
| R1 | S0/0/0 | 10.1.1.1 | 255.255.255.252 | N/A |
| R2 | G0/0 | 192.168.2.1 | 255.255.255.0 | N/A |
| R2 | S0/0/0 | 10.1.1.2 | 255.255.255.252 | N/A |
| R2 | S0/0/1 | 10.2.2.1 | 255.255.255.252 | N/A |
| R3 | G0/0 | 192.168.3.1 | 255.255.255.0 | N/A |
| R3 | S0/0/0 | 10.2.2.2 | 255.255.255.252 | N/A |
| PC1 | NIC | 192.168.1.10 | 255.255.255.0 | 192.168.1.1 |
| PC2 | NIC | 192.168.2.10 | 255.255.255.0 | 192.168.2.1 |
| PC3 | NIC | 192.168.3.10 | 255.255.255.0 | 192.168.3.1 |

Connections:
- R1 S0/0/0 (DCE) -- R2 S0/0/0
- R2 S0/0/1 (DCE) -- R3 S0/0/0
- R1 G0/0 -- S1 G0/1
- R2 G0/0 -- S2 G0/1
- R3 G0/0 -- S3 G0/1
- PC1 Fa0 -- S1 Fa0/1
- PC2 Fa0 -- S2 Fa0/1
- PC3 Fa0 -- S3 Fa0/1

Routing:
- Configure OSPF process 1 area 0 on R1, R2, and R3.
- R1 router-id 1.1.1.1
- R2 router-id 2.2.2.2
- R3 router-id 3.3.3.3
- Ping from PC1 to 192.168.3.10 and traceroute from PC1 to 192.168.3.10.
""",
    },
    "dhcp_service": {
        "title": "Lab 06: Cisco IOS DHCP Server with Exclusions & DNS",
        "text": """Title: Cisco IOS DHCP Server with Exclusions and DNS
Objectives:
- Configure R1 as the DHCP server for LAN 192.168.50.0/24 excluding .1 through .10.
- Configure PC1 and PC2 to receive IP addresses automatically via DHCP.
- Configure DNS Server1 with A-record intranet.kh.local.

Devices:
- Routers: R1 (2911)
- Switches: S1 (2960-24TT)
- PCs: PC1, PC2
- Servers: Server1

Addressing Table:
| Device | Interface | IP Address | Subnet Mask | Default Gateway |
| R1 | G0/0 | 192.168.50.1 | 255.255.255.0 | N/A |
| Server1 | NIC | 192.168.50.5 | 255.255.255.0 | 192.168.50.1 |
| PC1 | NIC | DHCP | DHCP | DHCP |
| PC2 | NIC | DHCP | DHCP | DHCP |

Connections:
- R1 G0/0 -- S1 G0/1
- Server1 Fa0 -- S1 Fa0/1
- PC1 Fa0 -- S1 Fa0/2
- PC2 Fa0 -- S1 Fa0/3

Services:
- Excluded addresses 192.168.50.1 - 192.168.50.10
- R1 DHCP pool OFFICE_LAN 192.168.50.0/24 default-router 192.168.50.1 dns-server 192.168.50.5
- DNS record intranet.kh.local -> 192.168.50.5 and enable HTTP on Server1.
- Ping from PC1 to 192.168.50.5.
""",
    },
    "nat_acl": {
        "title": "Lab 07: Enterprise PAT/NAT Overload & Extended ACL Security",
        "text": """Title: Enterprise PAT/NAT Overload and Extended ACL Security
Objectives:
- Configure PAT (NAT overload) on Edge router R1 translating internal 192.168.100.0/24 to public interface G0/1.
- Configure static NAT for DMZ Server1 (192.168.100.20 -> 209.165.200.226).
- Configure Extended ACL 110 on R1 G0/0 in to block ICMP to ISP server while permitting HTTP and other traffic.

Devices:
- Routers: R1 (2911), ISP (2911)
- Switches: S1 (2960-24TT)
- PCs: PC1
- Servers: Server1, WebISP

Addressing Table:
| Device | Interface | IP Address | Subnet Mask | Default Gateway |
| R1 | G0/0 | 192.168.100.1 | 255.255.255.0 | N/A |
| R1 | G0/1 | 209.165.200.225 | 255.255.255.252 | N/A |
| ISP | G0/0 | 209.165.200.226 | 255.255.255.252 | N/A |
| ISP | G0/1 | 203.0.113.1 | 255.255.255.0 | N/A |
| PC1 | NIC | 192.168.100.10 | 255.255.255.0 | 192.168.100.1 |
| Server1 | NIC | 192.168.100.20 | 255.255.255.0 | 192.168.100.1 |
| WebISP | NIC | 203.0.113.10 | 255.255.255.0 | 203.0.113.1 |

Connections:
- R1 G0/0 -- S1 G0/1
- PC1 Fa0 -- S1 Fa0/1
- Server1 Fa0 -- S1 Fa0/2
- R1 G0/1 -- ISP G0/0
- ISP G0/1 -- WebISP Fa0

Configuration:
- Default route on R1 via 209.165.200.226
- Configure PAT overload on R1 with G0/0 inside and G0/1 outside.
- Static NAT 192.168.100.20 -> 209.165.200.226
- Extended ACL 110 on R1 G0/0 in: deny icmp 192.168.100.0/24 to 203.0.113.10
- Enable HTTP on WebISP and Server1.
- Ping from PC1 to 203.0.113.10.
""",
    },
}
