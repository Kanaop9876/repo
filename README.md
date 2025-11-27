# UnityHost VPS Manager Bot

Production-grade Discord bot for managing LXC containers on Ubuntu 22.04.

## 🚀 Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Bot

Edit the `.env` file and add your credentials:

```env
DISCORD_TOKEN=your_bot_token_here
MAIN_ADMIN_ID=your_discord_user_id
```

#### How to get Discord Bot Token:
1. Go to https://discord.com/developers/applications
2. Create a new application or select existing one
3. Go to "Bot" section
4. Click "Reset Token" and copy the token
5. Paste it in `.env` file

#### How to get your Discord User ID:
1. Enable Developer Mode in Discord (Settings → Advanced → Developer Mode)
2. Right-click your profile/name
3. Click "Copy User ID"
4. Paste it in `.env` file

### 3. Setup LXC (Ubuntu 22.04)

```bash
# Install LXD/LXC
sudo snap install lxd
sudo lxd init --auto

# Add your user to lxd group
sudo usermod -aG lxd $USER
newgrp lxd
```

### 4. Run the Bot

```bash
python bot.py
```

## 📋 Features

### User Commands
- `,ping` - Check bot latency
- `,uptime` - Show host and bot uptime
- `,myvps` - List your VPS
- `,panel` - Open VPS management panel
- `,share @user` - Share your VPS with another user
- `,unshare @user` - Revoke VPS access
- `,shared-panel @owner` - Access shared VPS

### Admin Commands
- `,deploy <ram> <cpu> <disk> @user` - Deploy new VPS
- `,remove-vps @user [number] [reason]` - Remove VPS
- `,suspend-vps <container> [reason]` - Suspend VPS
- `,unsuspend-vps <container>` - Unsuspend VPS
- `,resize-vps <container> [ram] [cpu] [disk]` - Resize resources
- `,backup-vps <container>` - Create snapshot
- `,restore-vps <container> <snapshot>` - Restore from snapshot
- `,serverstats` - View server statistics
- `,userinfo @user` - View user's VPS info
- `,vpsinfo [container]` - View VPS details
- `,stop-all-vps` - Emergency stop all VPS

### Main Admin Commands
- `,admin-add @user` - Add administrator
- `,admin-remove @user` - Remove administrator
- `,admin-list` - List all administrators

## 🎮 VPS Management Panel

The interactive panel includes:
- ▶️ **Start** - Start the VPS
- ⏹️ **Stop** - Stop the VPS
- 🔄 **Reinstall** - Reinstall OS (with confirmation)
- 🔐 **SSH** - Generate tmate SSH session
- 📊 **Stats** - View live statistics
- 🔄 **Refresh** - Reload panel

## ⚙️ Configuration

All settings can be configured in `.env`:

```env
# Required
DISCORD_TOKEN=your_token
MAIN_ADMIN_ID=your_id

# Optional
CPU_THRESHOLD=90.0              # Host CPU threshold for auto-shutdown
VPS_CPU_THRESHOLD=95.0          # Per-VPS CPU threshold for auto-suspend
VPS_RAM_THRESHOLD=95.0          # Per-VPS RAM threshold for auto-suspend
VPS_CHECK_INTERVAL=600          # Monitoring interval in seconds
LXC_STORAGE_POOL=default        # LXC storage pool name
```

## 🔒 Security Features

- Role-based permission system (User, Admin, Main Admin)
- Automatic resource monitoring
- VPS suspension on high resource usage
- Host CPU protection (auto-shutdown all VPS)
- Suspension history tracking
- Secure SSH session generation

## 📊 Monitoring

The bot includes two background monitoring systems:

1. **Host CPU Monitor** - Monitors host CPU usage every 60 seconds
   - Stops all VPS if threshold exceeded
   - Protects host system from overload

2. **VPS Resource Monitor** - Monitors individual VPS every 10 minutes
   - Auto-suspends VPS exceeding CPU/RAM limits
   - Notifies owners via DM
   - Tracks suspension history

## 🛠️ Troubleshooting

### Bot doesn't start
- Check if `DISCORD_TOKEN` is set correctly in `.env`
- Verify bot has proper intents enabled in Discord Developer Portal

### LXC commands fail
- Ensure LXC/LXD is installed: `lxc version`
- Check user is in lxd group: `groups`
- Initialize LXD if needed: `sudo lxd init`

### Permission errors
- Verify `MAIN_ADMIN_ID` matches your Discord user ID
- Use `,admin-list` to check admin list

## 📝 File Structure

```
lxc/
├── bot.py              # Main bot file (~3000 lines)
├── .env                # Configuration file
├── requirements.txt    # Python dependencies
├── vps_data.json       # VPS database (auto-created)
├── admin_data.json     # Admin list (auto-created)
└── unixnodes_bot.log   # Bot logs (auto-created)
```

## 🎯 Brand

- **Name**: UnixNodes
- **Prefix**: `,` (comma)
- **Theme**: Dark themed embeds with status colors

## 📄 License

This bot is provided as-is for educational and production use.

## 🤝 Support

For issues or questions, contact the bot administrator.
