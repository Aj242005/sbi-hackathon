"""
Project SANJOG — Deployment Setup Script
Sets up a fresh Ubuntu droplet with Docker, DuckDNS, and Caddy.

Usage:
    chmod +x scripts/setup_droplet.sh
    sudo ./scripts/setup_droplet.sh
"""

SETUP_SCRIPT = """#!/bin/bash
set -euo pipefail

echo "=========================================="
echo "  Project SANJOG — Droplet Setup"
echo "=========================================="

# --- Update system ---
echo "\\n🔄 Updating system packages..."
apt-get update && apt-get upgrade -y

# --- Install Docker ---
echo "\\n🐳 Installing Docker..."
curl -fsSL https://get.docker.com -o get-docker.sh
sh get-docker.sh
rm get-docker.sh

# --- Install Docker Compose ---
echo "\\n📦 Installing Docker Compose..."
apt-get install -y docker-compose-plugin

# --- Setup DuckDNS ---
echo "\\n🦆 Setting up DuckDNS..."
DUCKDNS_DIR=/opt/duckdns
mkdir -p $DUCKDNS_DIR

cat > $DUCKDNS_DIR/duck.sh << 'DUCKEOF'
#!/bin/bash
# Replace YOUR_DOMAIN and YOUR_TOKEN with actual values
echo url="https://www.duckdns.org/update?domains=YOUR_DOMAIN&token=YOUR_TOKEN&ip=" | curl -k -o $DUCKDNS_DIR/duck.log -K -
DUCKEOF

chmod +x $DUCKDNS_DIR/duck.sh

# Add cron job to update DuckDNS every 5 minutes
(crontab -l 2>/dev/null; echo "*/5 * * * * $DUCKDNS_DIR/duck.sh >/dev/null 2>&1") | crontab -

echo "\\n✅ DuckDNS cron job installed (edit $DUCKDNS_DIR/duck.sh with your domain/token)"

# --- Setup project directory ---
echo "\\n📁 Setting up project directory..."
PROJECT_DIR=/opt/sanjog
mkdir -p $PROJECT_DIR

echo "\\n=========================================="
echo "  ✅ Setup Complete!"
echo "=========================================="
echo ""
echo "Next steps:"
echo "  1. Edit $DUCKDNS_DIR/duck.sh with your DuckDNS domain and token"
echo "  2. Run: $DUCKDNS_DIR/duck.sh (test DuckDNS update)"
echo "  3. Clone your repo to $PROJECT_DIR"
echo "  4. Copy .env.example to .env and fill in values"
echo "  5. Run: cd $PROJECT_DIR && docker compose --profile prod up -d"
echo ""
"""

if __name__ == "__main__":
    with open("scripts/setup_droplet.sh", "w") as f:
        f.write(SETUP_SCRIPT)
    print("Generated: scripts/setup_droplet.sh")
