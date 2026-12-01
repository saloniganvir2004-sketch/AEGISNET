#!/usr/bin/env bash
set -euo pipefail

# Linux iproute2 network namespace & tc netem emulation helper for AEGISNET.
# Requires Linux kernel (Ubuntu/Debian/Alpine/Containerlab host or Linux VM on Apple Silicon).

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "[ERROR] Linux kernel required for iproute2 network namespaces and tc netem." >&2
  echo "Current OS: $(uname -s) ($(uname -m)). Run inside a Linux VM or Docker container with --privileged." >&2
  exit 1
fi

ACTION="${1:-up}"

if [[ "$ACTION" == "up" ]]; then
  for ns in aegis-ep1 aegis-r1 aegis-r2 aegis-ep2; do
    ip netns add "$ns" 2>/dev/null || true
    ip netns exec "$ns" ip link set lo up
  done

  ip link add veth-ep1-r1 type veth peer name veth-r1-ep1
  ip link add veth-r1-r2 type veth peer name veth-r2-r1
  ip link add veth-r2-ep2 type veth peer name veth-ep2-r2

  ip link set veth-ep1-r1 netns aegis-ep1
  ip link set veth-r1-ep1 netns aegis-r1
  ip link set veth-r1-r2 netns aegis-r1
  ip link set veth-r2-r1 netns aegis-r2
  ip link set veth-r2-ep2 netns aegis-r2
  ip link set veth-ep2-r2 netns aegis-ep2

  ip netns exec aegis-ep1 ip addr add 10.20.1.10/24 dev veth-ep1-r1
  ip netns exec aegis-ep1 ip link set veth-ep1-r1 up
  ip netns exec aegis-r1 ip addr add 10.20.1.1/24 dev veth-r1-ep1
  ip netns exec aegis-r1 ip link set veth-r1-ep1 up

  ip netns exec aegis-r1 ip addr add 10.100.12.1/30 dev veth-r1-r2
  ip netns exec aegis-r1 ip link set veth-r1-r2 up
  ip netns exec aegis-r2 ip addr add 10.100.12.2/30 dev veth-r2-r1
  ip netns exec aegis-r2 ip link set veth-r2-r1 up

  ip netns exec aegis-r2 ip addr add 10.20.2.1/24 dev veth-r2-ep2
  ip netns exec aegis-r2 ip link set veth-r2-ep2 up
  ip netns exec aegis-ep2 ip addr add 10.20.2.10/24 dev veth-ep2-r2
  ip netns exec aegis-ep2 ip link set veth-ep2-r2 up

  ip netns exec aegis-r1 sysctl -w net.ipv4.ip_forward=1 >/dev/null
  ip netns exec aegis-r2 sysctl -w net.ipv4.ip_forward=1 >/dev/null

  ip netns exec aegis-ep1 ip route add default via 10.20.1.1
  ip netns exec aegis-ep2 ip route add default via 10.20.2.1
  ip netns exec aegis-r1 ip route add 10.20.2.0/24 via 10.100.12.2
  ip netns exec aegis-r2 ip route add 10.20.1.0/24 via 10.100.12.1

  # Apply 4ms propagation delay on core link via tc netem
  ip netns exec aegis-r1 tc qdisc add dev veth-r1-r2 root netem delay 4ms 0.2ms
  echo "[OK] Linux netns lab provisioned. Test with: ip netns exec aegis-ep1 ping -c 3 10.20.2.10"

elif [[ "$ACTION" == "fail-core" ]]; then
  ip netns exec aegis-r1 ip link set veth-r1-r2 down
  echo "[OK] Core link veth-r1-r2 set DOWN."

elif [[ "$ACTION" == "down" ]]; then
  for ns in aegis-ep1 aegis-r1 aegis-r2 aegis-ep2; do
    ip netns del "$ns" 2>/dev/null || true
  done
  echo "[OK] Cleaned up AEGISNET Linux namespaces."
else
  echo "Usage: $0 [up|fail-core|down]" >&2
  exit 1
fi
