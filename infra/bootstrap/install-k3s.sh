#!/usr/bin/env bash
# One-time privileged bootstrap for a single-node k3s on khuathieu-server.
# Run as:  sudo ./infra/bootstrap/install-k3s.sh <username>
# Idempotent: re-running upgrades/reconfigures k3s to the pinned version.
set -euo pipefail

K3S_VERSION="${K3S_VERSION:-v1.37.2+k3s1}"
TARGET_USER="${1:-${SUDO_USER:-}}"
PUBLIC_IFACE="${PUBLIC_IFACE:-eth0}"

[[ $EUID -eq 0 ]] || { echo "must run as root (sudo)"; exit 1; }
[[ -n "$TARGET_USER" ]] || { echo "usage: sudo $0 <username>"; exit 1; }

TS_IP="$(ip -4 -o addr show tailscale0 2>/dev/null | awk '{print $4}' | cut -d/ -f1 || true)"
HOST_SHORT="$(hostname -s)"

echo ">> [1/5] k3s config"
mkdir -p /etc/rancher/k3s
# Pods must not use the host resolver: it points at Tailscale MagicDNS
# (100.100.100.100), which is not reliably reachable from the pod network.
cat > /etc/rancher/k3s/resolv.conf <<'EOF'
nameserver 1.1.1.1
nameserver 8.8.8.8
EOF

SANS=("$HOST_SHORT")
if [[ -n "$TS_IP" ]]; then
  SANS+=("$TS_IP")
  TS_SUFFIX="$(tailscale status --json 2>/dev/null | sed -n 's/.*"MagicDNSSuffix": *"\([^"]*\)".*/\1/p' | head -1 || true)"
  [[ -n "$TS_SUFFIX" ]] && SANS+=("${HOST_SHORT}.${TS_SUFFIX}")
fi

{
echo 'write-kubeconfig-mode: "0600"'
echo 'tls-san:'
for s in "${SANS[@]}"; do echo "  - \"$s\""; done
cat <<'EOF'
# Host nginx already owns :80/:443 -> no Traefik, no ServiceLB.
disable:
  - traefik
  - servicelb
# Single node: no overlay needed, and host-gw opens no VXLAN port.
flannel-backend: host-gw
resolv-conf: /etc/rancher/k3s/resolv.conf
# NodePorts answer only on loopback and the Tailscale range, never on the public IP.
kube-proxy-arg:
  - "nodeport-addresses=127.0.0.0/8,100.64.0.0/10"
kubelet-arg:
  - "eviction-hard=memory.available<300Mi,nodefs.available<10%"
  - "system-reserved=memory=1Gi"
EOF
} > /etc/rancher/k3s/config.yaml

echo ">> [2/5] firewall guard (public interface only, does not touch other rules)"
cat > /etc/k3s-guard.nft <<EOF
table inet k3s_guard
delete table inet k3s_guard
table inet k3s_guard {
  chain input {
    type filter hook input priority filter - 5; policy accept;
    iifname "${PUBLIC_IFACE}" tcp dport { 6443, 10250, 10256, 9100 } drop
  }
}
EOF
cat > /etc/systemd/system/k3s-guard.service <<'EOF'
[Unit]
Description=Block k3s/kubelet/node-exporter ports on the public interface
Before=k3s.service
After=network-pre.target
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f /etc/k3s-guard.nft
ExecStop=/usr/sbin/nft delete table inet k3s_guard
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now k3s-guard.service
systemctl restart k3s-guard.service

echo ">> [3/5] install k3s ${K3S_VERSION}"
curl -sfL https://get.k3s.io | INSTALL_K3S_VERSION="${K3S_VERSION}" sh -s - server

echo ">> [4/5] kubeconfig for ${TARGET_USER}"
USER_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"
install -d -m 700 -o "$TARGET_USER" -g "$TARGET_USER" "$USER_HOME/.kube"
install -m 600 -o "$TARGET_USER" -g "$TARGET_USER" /etc/rancher/k3s/k3s.yaml "$USER_HOME/.kube/config"
if [[ -n "$TS_IP" ]]; then
  sed "s#https://127.0.0.1:6443#https://${TS_IP}:6443#" /etc/rancher/k3s/k3s.yaml \
    > "$USER_HOME/.kube/config-tailscale"
  chown "$TARGET_USER:$TARGET_USER" "$USER_HOME/.kube/config-tailscale"
  chmod 600 "$USER_HOME/.kube/config-tailscale"
fi

echo ">> [5/5] wait for node Ready"
for _ in $(seq 1 60); do
  k3s kubectl get nodes 2>/dev/null | grep -q " Ready " && break
  sleep 2
done
k3s kubectl get nodes -o wide
echo
echo "Done. Next (as ${TARGET_USER}, no sudo):  make -C ~/doan/infra up"
