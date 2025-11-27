#!/usr/bin/env python3
"""
UnityHost VPS Manager Bot
A production-grade Discord bot for managing LXC containers
Built with discord.py 2.x for Ubuntu 22.04

Author: UnityHost Team
Version: 1.0.0
"""

# ========================================
# IMPORTS & DEPENDENCIES
# ========================================
import discord
from discord.ext import commands, tasks
from discord import app_commands
import asyncio
import subprocess
import json
import os
import sys
import logging
import traceback
from typing import Optional, List, Dict, Any, Tuple
from datetime import datetime, timedelta
import time
import re
from pathlib import Path

# Load environment variables from .env file
try:
    from dotenv import load_dotenv
    load_dotenv()
    logger_temp = logging.getLogger('dotenv')
    logger_temp.info("Loaded .env file successfully")
except ImportError:
    # python-dotenv not installed, will use system environment variables
    pass

# ========================================
# LOGGING SETUP
# ========================================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('unixnodes_bot.log', encoding='utf-8')
    ]
)
logger = logging.getLogger('UnixNodes')

# ========================================
# CONSTANTS & GLOBALS
# ========================================
VPS_DATA_FILE = "vps_data.json"
ADMIN_DATA_FILE = "admin_data.json"

# Embed colors
COLOR_SUCCESS = 0x00ff00  # Green
COLOR_ERROR = 0xff1744    # Red/Pink
COLOR_WARNING = 0xff9800  # Orange
COLOR_INFO = 0x2196f3     # Blue
COLOR_DARK = 0x1a1a1a     # Dark grey/black

# Brand
BRAND_NAME = "UnityHost"
BRAND_FOOTER = f"{BRAND_NAME} VPS Manager • Made by Kanha"

# Global flags for monitoring
CPU_MONITOR_ENABLED = True
VPS_MONITOR_ENABLED = True

# Bot start time
BOT_START_TIME = None

# ========================================
# UTILITY FUNCTIONS - SHELL EXECUTION
# ========================================

async def run_command(cmd: str, timeout: int = 30) -> Tuple[int, str, str]:
    """
    Execute a shell command asynchronously with timeout.
    
    Args:
        cmd: Command string to execute
        timeout: Maximum execution time in seconds
        
    Returns:
        Tuple of (return_code, stdout, stderr)
    """
    try:
        logger.debug(f"Executing command: {cmd}")
        process = await asyncio.create_subprocess_shell(
            cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            shell=True
        )
        
        try:
            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout
            )
            return_code = process.returncode
            
            stdout_str = stdout.decode('utf-8', errors='ignore').strip()
            stderr_str = stderr.decode('utf-8', errors='ignore').strip()
            
            logger.debug(f"Command completed with code {return_code}")
            return return_code, stdout_str, stderr_str
            
        except asyncio.TimeoutError:
            logger.error(f"Command timed out after {timeout}s: {cmd}")
            process.kill()
            await process.wait()
            return -1, "", f"Command timed out after {timeout} seconds"
            
    except Exception as e:
        logger.error(f"Command execution error: {e}")
        return -1, "", str(e)


async def run_lxc_command(args: List[str], timeout: int = 30) -> Tuple[int, str, str]:
    """
    Execute an LXC command safely.
    
    Args:
        args: List of command arguments (without 'lxc' prefix)
        timeout: Maximum execution time
        
    Returns:
        Tuple of (return_code, stdout, stderr)
    """
    cmd = "lxc " + " ".join(args)
    return await run_command(cmd, timeout)


async def container_exists(name: str) -> bool:
    """Check if a container exists."""
    code, stdout, _ = await run_lxc_command(["list", "-c", "n", "-f", "csv"])
    if code == 0:
        containers = [line.strip() for line in stdout.split('\n') if line.strip()]
        return name in containers
    return False


# ========================================
# UTILITY FUNCTIONS - JSON DATABASE
# ========================================

def load_json_file(filepath: str, default: Any = None) -> Any:
    """
    Load JSON data from file with error handling.
    
    Args:
        filepath: Path to JSON file
        default: Default value if file doesn't exist or is invalid
        
    Returns:
        Loaded data or default value
    """
    try:
        if os.path.exists(filepath):
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
                logger.debug(f"Loaded {filepath}")
                return data
        else:
            logger.info(f"File {filepath} not found, using default")
            return default if default is not None else {}
    except json.JSONDecodeError as e:
        logger.error(f"JSON decode error in {filepath}: {e}")
        return default if default is not None else {}
    except Exception as e:
        logger.error(f"Error loading {filepath}: {e}")
        return default if default is not None else {}


def save_json_file(filepath: str, data: Any) -> bool:
    """
    Save data to JSON file with error handling.
    
    Args:
        filepath: Path to JSON file
        data: Data to save
        
    Returns:
        True if successful, False otherwise
    """
    try:
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        logger.debug(f"Saved {filepath}")
        return True
    except Exception as e:
        logger.error(f"Error saving {filepath}: {e}")
        return False


def load_vps_data() -> Dict[str, Any]:
    """Load VPS data from JSON file."""
    default = {"vps": []}
    return load_json_file(VPS_DATA_FILE, default)


def save_vps_data(data: Dict[str, Any]) -> bool:
    """Save VPS data to JSON file."""
    return save_json_file(VPS_DATA_FILE, data)


def load_admin_data() -> Dict[str, Any]:
    """Load admin data from JSON file."""
    default = {"admins": []}
    return load_json_file(ADMIN_DATA_FILE, default)


def save_admin_data(data: Dict[str, Any]) -> bool:
    """Save admin data to JSON file."""
    return save_json_file(ADMIN_DATA_FILE, data)


# ========================================
# UTILITY FUNCTIONS - VPS DATA HELPERS
# ========================================

def get_user_vps_list(user_id: int) -> List[Dict[str, Any]]:
    """Get all VPS owned by a user."""
    data = load_vps_data()
    return [vps for vps in data.get("vps", []) if vps.get("owner_id") == user_id]


def get_vps_by_container_name(container_name: str) -> Optional[Dict[str, Any]]:
    """Get VPS data by container name."""
    data = load_vps_data()
    for vps in data.get("vps", []):
        if vps.get("container_name") == container_name:
            return vps
    return None


def get_vps_by_owner_and_index(owner_id: int, index: int) -> Optional[Dict[str, Any]]:
    """Get VPS by owner and index number."""
    user_vps = get_user_vps_list(owner_id)
    if 0 <= index < len(user_vps):
        return user_vps[index]
    return None


def add_vps_to_database(vps_data: Dict[str, Any]) -> bool:
    """Add a new VPS to the database."""
    data = load_vps_data()
    data["vps"].append(vps_data)
    return save_vps_data(data)


def update_vps_in_database(container_name: str, updates: Dict[str, Any]) -> bool:
    """Update VPS data in database."""
    data = load_vps_data()
    for vps in data["vps"]:
        if vps.get("container_name") == container_name:
            vps.update(updates)
            return save_vps_data(data)
    return False


def remove_vps_from_database(container_name: str) -> bool:
    """Remove VPS from database."""
    data = load_vps_data()
    original_count = len(data["vps"])
    data["vps"] = [vps for vps in data["vps"] if vps.get("container_name") != container_name]
    if len(data["vps"]) < original_count:
        return save_vps_data(data)
    return False


def generate_container_name(user_id: int) -> str:
    """Generate unique container name for user."""
    user_vps = get_user_vps_list(user_id)
    index = len(user_vps) + 1
    return f"unityhost-paid-{index:03d}"


# ========================================
# UTILITY FUNCTIONS - ADMIN HELPERS
# ========================================

def is_user_admin(user_id: int, main_admin_id: int) -> bool:
    """Check if user is an admin (including main admin)."""
    if user_id == main_admin_id:
        return True
    admin_data = load_admin_data()
    return str(user_id) in admin_data.get("admins", [])


def is_user_main_admin(user_id: int, main_admin_id: int) -> bool:
    """Check if user is the main admin."""
    return user_id == main_admin_id


def add_admin(user_id: int) -> bool:
    """Add user to admin list."""
    admin_data = load_admin_data()
    user_id_str = str(user_id)
    if user_id_str not in admin_data.get("admins", []):
        admin_data.setdefault("admins", []).append(user_id_str)
        return save_admin_data(admin_data)
    return False


def remove_admin(user_id: int) -> bool:
    """Remove user from admin list."""
    admin_data = load_admin_data()
    user_id_str = str(user_id)
    if user_id_str in admin_data.get("admins", []):
        admin_data["admins"].remove(user_id_str)
        return save_admin_data(admin_data)
    return False


def get_all_admins() -> List[str]:
    """Get list of all admin IDs."""
    admin_data = load_admin_data()
    return admin_data.get("admins", [])


# ========================================
# UTILITY FUNCTIONS - EMBED HELPERS
# ========================================

def truncate_text(text: str, max_length: int = 2000) -> str:
    """Truncate text to maximum length."""
    if len(text) <= max_length:
        return text
    return text[:max_length - 15] + "\n... (truncated)"


def create_embed(
    title: str,
    description: str = "",
    color: int = COLOR_DARK,
    footer: str = BRAND_FOOTER
) -> discord.Embed:
    """
    Create a base embed with branding.
    
    Args:
        title: Embed title
        description: Embed description
        color: Embed color
        footer: Footer text
        
    Returns:
        discord.Embed object
    """
    # Truncate title and description
    title = truncate_text(title, 256)
    description = truncate_text(description, 4096)
    
    embed = discord.Embed(
        title=title,
        description=description,
        color=color,
        timestamp=datetime.utcnow()
    )
    
    if footer:
        embed.set_footer(text=footer)
    
    return embed


def create_success_embed(title: str, description: str = "") -> discord.Embed:
    """Create a success-themed embed."""
    return create_embed(f"✅ {title}", description, COLOR_SUCCESS)


def create_error_embed(title: str, description: str = "") -> discord.Embed:
    """Create an error-themed embed."""
    return create_embed(f"❌ {title}", description, COLOR_ERROR)


def create_warning_embed(title: str, description: str = "") -> discord.Embed:
    """Create a warning-themed embed."""
    return create_embed(f"⚠️ {title}", description, COLOR_WARNING)


def create_info_embed(title: str, description: str = "") -> discord.Embed:
    """Create an info-themed embed."""
    return create_embed(f"ℹ️ {title}", description, COLOR_INFO)


# ========================================
# UTILITY FUNCTIONS - CONTAINER STATS
# ========================================

async def get_container_status(container_name: str) -> str:
    """
    Get container status (RUNNING, STOPPED, etc.).
    
    Args:
        container_name: Name of the container
        
    Returns:
        Status string or "UNKNOWN"
    """
    code, stdout, _ = await run_lxc_command(["list", container_name, "-c", "s", "-f", "csv"])
    if code == 0 and stdout:
        return stdout.strip().upper()
    return "UNKNOWN"


async def get_container_cpu_pct(container_name: str) -> float:
    """
    Get container CPU usage percentage.
    
    Args:
        container_name: Name of the container
        
    Returns:
        CPU percentage (0-100) or 0.0 if unavailable
    """
    try:
        # Use top command inside container to get CPU usage
        code, stdout, _ = await run_lxc_command([
            "exec", container_name, "--",
            "top", "-bn1"
        ], timeout=10)
        
        if code == 0 and stdout:
            # Parse top output for CPU idle percentage
            for line in stdout.split('\n'):
                if 'Cpu(s)' in line or '%Cpu' in line:
                    # Extract idle percentage
                    match = re.search(r'(\d+\.?\d*)\s*id', line)
                    if match:
                        idle = float(match.group(1))
                        return round(100.0 - idle, 2)
        return 0.0
    except Exception as e:
        logger.error(f"Error getting CPU for {container_name}: {e}")
        return 0.0


async def get_container_ram_pct(container_name: str) -> float:
    """
    Get container RAM usage percentage.
    
    Args:
        container_name: Name of the container
        
    Returns:
        RAM percentage (0-100) or 0.0 if unavailable
    """
    try:
        code, stdout, _ = await run_lxc_command([
            "exec", container_name, "--",
            "free", "-m"
        ], timeout=10)
        
        if code == 0 and stdout:
            lines = stdout.split('\n')
            for line in lines:
                if line.startswith('Mem:'):
                    parts = line.split()
                    if len(parts) >= 3:
                        total = float(parts[1])
                        used = float(parts[2])
                        if total > 0:
                            return round((used / total) * 100, 2)
        return 0.0
    except Exception as e:
        logger.error(f"Error getting RAM for {container_name}: {e}")
        return 0.0


async def get_container_memory_pretty(container_name: str) -> str:
    """
    Get container memory usage in pretty format.
    
    Args:
        container_name: Name of the container
        
    Returns:
        String like "512MB / 2048MB (25%)" or "N/A"
    """
    try:
        code, stdout, _ = await run_lxc_command([
            "exec", container_name, "--",
            "free", "-m"
        ], timeout=10)
        
        if code == 0 and stdout:
            lines = stdout.split('\n')
            for line in lines:
                if line.startswith('Mem:'):
                    parts = line.split()
                    if len(parts) >= 3:
                        total = int(parts[1])
                        used = int(parts[2])
                        pct = round((used / total) * 100, 1) if total > 0 else 0
                        return f"{used}MB / {total}MB ({pct}%)"
        return "N/A"
    except Exception as e:
        logger.error(f"Error getting memory info for {container_name}: {e}")
        return "N/A"


async def get_container_disk_pretty(container_name: str) -> str:
    """
    Get container disk usage in pretty format.
    
    Args:
        container_name: Name of the container
        
    Returns:
        String like "5.2G / 20G (26%)" or "N/A"
    """
    try:
        code, stdout, _ = await run_lxc_command([
            "exec", container_name, "--",
            "df", "-h", "/"
        ], timeout=10)
        
        if code == 0 and stdout:
            lines = stdout.split('\n')
            if len(lines) >= 2:
                parts = lines[1].split()
                if len(parts) >= 5:
                    size = parts[1]
                    used = parts[2]
                    pct = parts[4]
                    return f"{used} / {size} ({pct})"
        return "N/A"
    except Exception as e:
        logger.error(f"Error getting disk info for {container_name}: {e}")
        return "N/A"


# ========================================
# VPS LIFECYCLE FUNCTIONS
# ========================================

async def create_vps_container(
    container_name: str,
    ram_gb: int,
    cpu_cores: int,
    disk_gb: int,
    storage_pool: str = "default"
) -> Tuple[bool, str]:
    """
    Create and configure a new LXC container.
    
    Args:
        container_name: Unique name for the container
        ram_gb: RAM in GB
        cpu_cores: Number of CPU cores
        disk_gb: Disk size in GB
        storage_pool: LXC storage pool name
        
    Returns:
        Tuple of (success: bool, message: str)
    """
    try:
        logger.info(f"Creating container {container_name} with {ram_gb}GB RAM, {cpu_cores} CPU, {disk_gb}GB disk")
        
        # Step 1: Initialize container
        code, stdout, stderr = await run_lxc_command([
            "init", "ubuntu:22.04", container_name,
            "--storage", storage_pool
        ], timeout=120)
        
        if code != 0:
            return False, f"Failed to initialize container: {stderr}"
        
        # Step 2: Set memory limit
        ram_mb = ram_gb * 1024
        code, _, stderr = await run_lxc_command([
            "config", "set", container_name,
            "limits.memory", f"{ram_mb}MB"
        ])
        
        if code != 0:
            await run_lxc_command(["delete", container_name, "--force"])
            return False, f"Failed to set memory limit: {stderr}"
        
        # Step 3: Set CPU limit
        code, _, stderr = await run_lxc_command([
            "config", "set", container_name,
            "limits.cpu", str(cpu_cores)
        ])
        
        if code != 0:
            await run_lxc_command(["delete", container_name, "--force"])
            return False, f"Failed to set CPU limit: {stderr}"
        
        # Step 4: Set disk size
        code, _, stderr = await run_lxc_command([
            "config", "device", "set", container_name,
            "root", "size", f"{disk_gb}GB"
        ])
        
        if code != 0:
            logger.warning(f"Could not set disk size (may not be supported): {stderr}")
        
        # Step 5: Start container
        code, _, stderr = await run_lxc_command(["start", container_name], timeout=60)
        
        if code != 0:
            await run_lxc_command(["delete", container_name, "--force"])
            return False, f"Failed to start container: {stderr}"
        
        # Step 6: Wait for container to be ready
        await asyncio.sleep(5)
        
        # Step 7: Install essential packages
        logger.info(f"Installing packages in {container_name}")
        
        # Update package list
        await run_lxc_command([
            "exec", container_name, "--",
            "apt-get", "update", "-qq"
        ], timeout=120)
        
        # Install packages
        packages = [
            "openssh-server", "curl", "wget", "htop", "tmate",
            "neofetch", "git", "nano", "vim", "net-tools",
            "iputils-ping", "sudo", "software-properties-common"
        ]
        
        code, _, stderr = await run_lxc_command([
            "exec", container_name, "--",
            "apt-get", "install", "-y", "-qq"
        ] + packages, timeout=300)
        
        if code != 0:
            logger.warning(f"Some packages failed to install: {stderr}")
        
        logger.info(f"Container {container_name} created successfully")
        return True, "Container created and configured successfully"
        
    except Exception as e:
        logger.error(f"Error creating container {container_name}: {e}")
        # Cleanup on failure
        await run_lxc_command(["delete", container_name, "--force"])
        return False, f"Unexpected error: {str(e)}"


async def start_container(container_name: str) -> Tuple[bool, str]:
    """Start a container."""
    code, stdout, stderr = await run_lxc_command(["start", container_name], timeout=60)
    if code == 0:
        return True, "Container started successfully"
    return False, f"Failed to start: {stderr}"


async def stop_container(container_name: str) -> Tuple[bool, str]:
    """Stop a container."""
    code, stdout, stderr = await run_lxc_command(["stop", container_name, "--force"], timeout=60)
    if code == 0:
        return True, "Container stopped successfully"
    return False, f"Failed to stop: {stderr}"


async def delete_container(container_name: str) -> Tuple[bool, str]:
    """Delete a container forcefully."""
    code, stdout, stderr = await run_lxc_command(["delete", container_name, "--force"], timeout=60)
    if code == 0:
        return True, "Container deleted successfully"
    return False, f"Failed to delete: {stderr}"


async def reinstall_container(container_name: str, ram_gb: int, cpu_cores: int, disk_gb: int) -> Tuple[bool, str]:
    """
    Reinstall a container (delete and recreate).
    
    Args:
        container_name: Name of container to reinstall
        ram_gb: RAM in GB
        cpu_cores: CPU cores
        disk_gb: Disk in GB
        
    Returns:
        Tuple of (success, message)
    """
    logger.info(f"Reinstalling container {container_name}")
    
    # Delete existing container
    await run_lxc_command(["delete", container_name, "--force"], timeout=60)
    
    # Wait a moment
    await asyncio.sleep(2)
    
    # Create new container
    return await create_vps_container(container_name, ram_gb, cpu_cores, disk_gb)


async def resize_container_resources(
    container_name: str,
    ram_gb: Optional[int] = None,
    cpu_cores: Optional[int] = None,
    disk_gb: Optional[int] = None
) -> Tuple[bool, str]:
    """
    Resize container resources.
    
    Args:
        container_name: Container to resize
        ram_gb: New RAM in GB (None to skip)
        cpu_cores: New CPU cores (None to skip)
        disk_gb: New disk in GB (None to skip)
        
    Returns:
        Tuple of (success, message)
    """
    try:
        # Check if container is running
        status = await get_container_status(container_name)
        was_running = status == "RUNNING"
        
        # Stop if running
        if was_running:
            success, msg = await stop_container(container_name)
            if not success:
                return False, f"Failed to stop container: {msg}"
            await asyncio.sleep(2)
        
        # Apply changes
        messages = []
        
        if ram_gb is not None:
            ram_mb = ram_gb * 1024
            code, _, stderr = await run_lxc_command([
                "config", "set", container_name,
                "limits.memory", f"{ram_mb}MB"
            ])
            if code == 0:
                messages.append(f"RAM set to {ram_gb}GB")
            else:
                messages.append(f"Failed to set RAM: {stderr}")
        
        if cpu_cores is not None:
            code, _, stderr = await run_lxc_command([
                "config", "set", container_name,
                "limits.cpu", str(cpu_cores)
            ])
            if code == 0:
                messages.append(f"CPU set to {cpu_cores} cores")
            else:
                messages.append(f"Failed to set CPU: {stderr}")
        
        if disk_gb is not None:
            code, _, stderr = await run_lxc_command([
                "config", "device", "set", container_name,
                "root", "size", f"{disk_gb}GB"
            ])
            if code == 0:
                messages.append(f"Disk set to {disk_gb}GB")
            else:
                messages.append(f"Failed to set disk: {stderr}")
        
        # Restart if it was running
        if was_running:
            success, msg = await start_container(container_name)
            if success:
                messages.append("Container restarted")
            else:
                messages.append(f"Warning: Failed to restart: {msg}")
        
        return True, "\n".join(messages)
        
    except Exception as e:
        logger.error(f"Error resizing {container_name}: {e}")
        return False, str(e)


async def create_snapshot(container_name: str, snapshot_name: str) -> Tuple[bool, str]:
    """Create a container snapshot."""
    code, stdout, stderr = await run_lxc_command([
        "snapshot", container_name, snapshot_name
    ], timeout=120)
    
    if code == 0:
        return True, f"Snapshot '{snapshot_name}' created successfully"
    return False, f"Failed to create snapshot: {stderr}"


async def restore_snapshot(container_name: str, snapshot_name: str) -> Tuple[bool, str]:
    """Restore a container from snapshot."""
    code, stdout, stderr = await run_lxc_command([
        "restore", container_name, snapshot_name
    ], timeout=120)
    
    if code == 0:
        return True, f"Restored from snapshot '{snapshot_name}'"
    return False, f"Failed to restore: {stderr}"


async def list_snapshots(container_name: str) -> List[str]:
    """List all snapshots for a container."""
    code, stdout, stderr = await run_lxc_command([
        "info", container_name
    ], timeout=30)
    
    if code != 0:
        return []
    
    snapshots = []
    in_snapshots_section = False
    
    for line in stdout.split('\n'):
        if 'Snapshots:' in line:
            in_snapshots_section = True
            continue
        
        if in_snapshots_section:
            if line.strip() and not line.startswith(' '):
                break
            if line.strip().startswith('-'):
                snapshot_name = line.strip().split()[0].replace('-', '', 1).strip(':')
                if snapshot_name:
                    snapshots.append(snapshot_name)
    
    return snapshots


async def generate_tmate_session(container_name: str) -> Tuple[bool, str]:
    """
    Generate a tmate SSH session for a container.
    
    Args:
        container_name: Container name
        
    Returns:
        Tuple of (success, ssh_command_or_error)
    """
    try:
        # Check if tmate is installed
        code, _, _ = await run_lxc_command([
            "exec", container_name, "--",
            "which", "tmate"
        ], timeout=10)
        
        if code != 0:
            # Install tmate
            logger.info(f"Installing tmate in {container_name}")
            await run_lxc_command([
                "exec", container_name, "--",
                "apt-get", "update", "-qq"
            ], timeout=60)
            
            code, _, stderr = await run_lxc_command([
                "exec", container_name, "--",
                "apt-get", "install", "-y", "-qq", "tmate"
            ], timeout=120)
            
            if code != 0:
                return False, f"Failed to install tmate: {stderr}"
        
        # Generate unique socket name
        timestamp = int(time.time())
        socket_name = f"/tmp/tmate-{timestamp}.sock"
        
        # Start tmate session in background
        await run_lxc_command([
            "exec", container_name, "--",
            "sh", "-c",
            f"tmate -S {socket_name} new-session -d"
        ], timeout=30)
        
        # Wait for session to initialize
        await asyncio.sleep(3)
        
        # Get SSH command
        code, stdout, stderr = await run_lxc_command([
            "exec", container_name, "--",
            "tmate", "-S", socket_name, "display", "-p", "#{tmate_ssh}"
        ], timeout=20)
        
        if code == 0 and stdout.strip():
            ssh_command = stdout.strip()
            return True, ssh_command
        else:
            return False, "Failed to retrieve SSH command"
            
    except Exception as e:
        logger.error(f"Error generating tmate session: {e}")
        return False, str(e)


# ========================================
# HOST SYSTEM FUNCTIONS
# ========================================

async def get_host_cpu_usage() -> float:
    """
    Get host CPU usage percentage.
    
    Returns:
        CPU usage percentage (0-100)
    """
    try:
        code, stdout, _ = await run_command("top -bn1 | grep 'Cpu(s)'", timeout=10)
        
        if code == 0 and stdout:
            match = re.search(r'(\d+\.?\d*)\s*id', stdout)
            if match:
                idle = float(match.group(1))
                return round(100.0 - idle, 2)
        return 0.0
    except Exception as e:
        logger.error(f"Error getting host CPU: {e}")
        return 0.0


async def get_host_uptime() -> str:
    """Get host system uptime."""
    code, stdout, _ = await run_command("uptime -p", timeout=5)
    if code == 0 and stdout:
        return stdout.strip()
    return "Unknown"


async def stop_all_containers() -> int:
    """
    Stop all running containers.
    
    Returns:
        Number of containers stopped
    """
    code, stdout, _ = await run_lxc_command(["list", "-c", "ns", "-f", "csv"])
    
    if code != 0:
        return 0
    
    count = 0
    for line in stdout.split('\n'):
        if not line.strip():
            continue
        parts = line.split(',')
        if len(parts) >= 2:
            name = parts[0].strip()
            status = parts[1].strip().upper()
            if status == "RUNNING":
                await stop_container(name)
                count += 1
    
    return count


# ========================================
# BACKGROUND MONITORING TASKS
# ========================================

async def cpu_monitor_task(bot):
    """Background task to monitor host CPU and stop all containers if threshold exceeded."""
    global CPU_MONITOR_ENABLED
    
    await bot.wait_until_ready()
    logger.info("CPU monitor task started")
    
    while not bot.is_closed():
        try:
            if CPU_MONITOR_ENABLED:
                cpu_usage = await get_host_cpu_usage()
                
                # Get threshold from config
                threshold = float(os.getenv("CPU_THRESHOLD", "90.0"))
                
                if cpu_usage >= threshold:
                    logger.warning(f"Host CPU usage ({cpu_usage}%) exceeded threshold ({threshold}%)")
                    logger.warning("Stopping all containers...")
                    
                    # Stop all containers
                    count = await stop_all_containers()
                    
                    # Update database
                    data = load_vps_data()
                    for vps in data.get("vps", []):
                        if vps.get("status") == "running":
                            vps["status"] = "stopped"
                            vps["suspended"] = False
                    save_vps_data(data)
                    
                    logger.warning(f"Stopped {count} containers due to high CPU usage")
            
            # Sleep for check interval
            await asyncio.sleep(60)
            
        except Exception as e:
            logger.error(f"Error in CPU monitor task: {e}")
            await asyncio.sleep(60)


async def vps_monitor_task(bot):
    """Background task to monitor individual VPS resource usage."""
    global VPS_MONITOR_ENABLED
    
    await bot.wait_until_ready()
    logger.info("VPS monitor task started")
    
    # Get check interval from config
    check_interval = int(os.getenv("VPS_CHECK_INTERVAL", "600"))
    
    while not bot.is_closed():
        try:
            if VPS_MONITOR_ENABLED:
                data = load_vps_data()
                
                for vps in data.get("vps", []):
                    try:
                        container_name = vps.get("container_name")
                        status = vps.get("status")
                        suspended = vps.get("suspended", False)
                        
                        # Only check running, non-suspended containers
                        if status != "running" or suspended:
                            continue
                        
                        # Get resource usage
                        cpu_pct = await get_container_cpu_pct(container_name)
                        ram_pct = await get_container_ram_pct(container_name)
                        
                        # Get thresholds
                        cpu_threshold = float(os.getenv("VPS_CPU_THRESHOLD", "95.0"))
                        ram_threshold = float(os.getenv("VPS_RAM_THRESHOLD", "95.0"))
                        
                        # Check if exceeded
                        if cpu_pct >= cpu_threshold or ram_pct >= ram_threshold:
                            logger.warning(f"VPS {container_name} exceeded limits (CPU: {cpu_pct}%, RAM: {ram_pct}%)")
                            
                            # Auto-suspend
                            success, msg = await stop_container(container_name)
                            
                            if success:
                                # Update database
                                vps["status"] = "suspended"
                                vps["suspended"] = True
                                
                                # Add suspension event
                                suspension_event = {
                                    "timestamp": datetime.utcnow().isoformat(),
                                    "reason": f"Auto-suspended: High resource usage (CPU: {cpu_pct}%, RAM: {ram_pct}%)",
                                    "by": "Auto-System"
                                }
                                
                                if "suspension_history" not in vps:
                                    vps["suspension_history"] = []
                                vps["suspension_history"].append(suspension_event)
                                
                                save_vps_data(data)
                                
                                # Try to DM owner
                                try:
                                    owner_id = vps.get("owner_id")
                                    user = await bot.fetch_user(owner_id)
                                    
                                    embed = create_warning_embed(
                                        "VPS Auto-Suspended",
                                        f"**Container:** `{container_name}`\n"
                                        f"**Reason:** High resource usage\n"
                                        f"**CPU Usage:** {cpu_pct}%\n"
                                        f"**RAM Usage:** {ram_pct}%\n\n"
                                        f"Your VPS has been automatically suspended to protect system resources. "
                                        f"Please contact an administrator to review and unsuspend your VPS."
                                    )
                                    
                                    await user.send(embed=embed)
                                except Exception as dm_error:
                                    logger.error(f"Could not DM user {owner_id}: {dm_error}")
                                
                                logger.info(f"Auto-suspended {container_name}")
                    
                    except Exception as vps_error:
                        logger.error(f"Error checking VPS {vps.get('container_name')}: {vps_error}")
                        continue
            
            # Sleep for check interval
            await asyncio.sleep(check_interval)
            
        except Exception as e:
            logger.error(f"Error in VPS monitor task: {e}")
            await asyncio.sleep(check_interval)


# ========================================
# BOT INITIALIZATION
# ========================================

# Setup intents
intents = discord.Intents.default()
intents.members = True
intents.message_content = True
intents.guilds = True

# Create bot instance
bot = commands.Bot(
    command_prefix=",",
    intents=intents,
    help_command=None  # Disable default help
)


# ========================================
# PERMISSION CHECK DECORATORS
# ========================================

def is_admin():
    """Check if user is an admin."""
    async def predicate(ctx):
        main_admin_id = int(os.getenv("MAIN_ADMIN_ID", "0"))
        if is_user_admin(ctx.author.id, main_admin_id):
            return True
        raise commands.CheckFailure("❌ Access Denied: This command requires administrator permissions.")
    return commands.check(predicate)


def is_main_admin():
    """Check if user is the main admin."""
    async def predicate(ctx):
        main_admin_id = int(os.getenv("MAIN_ADMIN_ID", "0"))
        if is_user_main_admin(ctx.author.id, main_admin_id):
            return True
        raise commands.CheckFailure("❌ Access Denied: This command requires main administrator permissions.")
    return commands.check(predicate)


# ========================================
# DISCORD UI VIEWS - VPS MANAGEMENT PANEL
# ========================================

class ConfirmReinstallView(discord.ui.View):
    """Confirmation view for VPS reinstall."""
    
    def __init__(self, container_name: str, vps_data: Dict[str, Any], user_id: int):
        super().__init__(timeout=60)
        self.container_name = container_name
        self.vps_data = vps_data
        self.user_id = user_id
        self.confirmed = False
    
    @discord.ui.button(label="⚠️ Confirm Reinstall", style=discord.ButtonStyle.danger)
    async def confirm_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                embed=create_error_embed("Access Denied", "This is not your panel."),
                ephemeral=True
            )
            return
        
        await interaction.response.defer()
        
        # Perform reinstall
        ram_gb = self.vps_data.get("ram_gb", 2)
        cpu_cores = self.vps_data.get("cpu_cores", 2)
        disk_gb = self.vps_data.get("disk_gb", 20)
        
        success, msg = await reinstall_container(self.container_name, ram_gb, cpu_cores, disk_gb)
        
        if success:
            # Update database
            update_vps_in_database(self.container_name, {"status": "running"})
            
            embed = create_success_embed(
                "VPS Reinstalled",
                f"**Container:** `{self.container_name}`\n"
                f"Your VPS has been reinstalled with a fresh Ubuntu 22.04 image.\n"
                f"All previous data has been wiped."
            )
        else:
            embed = create_error_embed("Reinstall Failed", msg)
        
        await interaction.followup.send(embed=embed)
        self.stop()
    
    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                embed=create_error_embed("Access Denied", "This is not your panel."),
                ephemeral=True
            )
            return
        
        await interaction.response.send_message(
            embed=create_info_embed("Cancelled", "Reinstall operation cancelled."),
            ephemeral=True
        )
        self.stop()


class VPSManagementPanel(discord.ui.View):
    """Interactive VPS management panel with buttons."""
    
    def __init__(self, container_name: str, vps_data: Dict[str, Any], user_id: int, is_shared: bool = False):
        super().__init__(timeout=300)
        self.container_name = container_name
        self.vps_data = vps_data
        self.user_id = user_id
        self.is_shared = is_shared
        
        # Remove reinstall button for shared users
        if is_shared:
            self.remove_item(self.reinstall_button)
    
    async def get_panel_embed(self) -> discord.Embed:
        """Generate the panel embed with current stats."""
        # Get current status
        status = await get_container_status(self.container_name)
        
        # Get resource info
        ram_gb = self.vps_data.get("ram_gb", "N/A")
        cpu_cores = self.vps_data.get("cpu_cores", "N/A")
        disk_gb = self.vps_data.get("disk_gb", "N/A")
        
        # Build description
        desc = f"**Container:** `{self.container_name}`\n"
        desc += f"**Status:** {status}\n"
        desc += f"**Suspended:** {'Yes' if self.vps_data.get('suspended', False) else 'No'}\n\n"
        
        desc += f"**Allocated Resources:**\n"
        desc += f"├ RAM: {ram_gb} GB\n"
        desc += f"├ CPU: {cpu_cores} cores\n"
        desc += f"└ Disk: {disk_gb} GB\n\n"
        
        # Get live stats if running
        if status == "RUNNING":
            cpu_pct = await get_container_cpu_pct(self.container_name)
            ram_pct = await get_container_ram_pct(self.container_name)
            memory_info = await get_container_memory_pretty(self.container_name)
            disk_info = await get_container_disk_pretty(self.container_name)
            
            desc += f"**Live Statistics:**\n"
            desc += f"├ CPU Usage: {cpu_pct}%\n"
            desc += f"├ RAM Usage: {ram_pct}% ({memory_info})\n"
            desc += f"└ Disk Usage: {disk_info}\n"
        else:
            desc += f"**Live Statistics:** N/A (Container not running)\n"
        
        # Show owner if viewing someone else's VPS
        if self.is_shared or self.user_id != self.vps_data.get("owner_id"):
            owner_id = self.vps_data.get("owner_id")
            desc += f"\n**Owner:** <@{owner_id}>\n"
        
        embed = create_info_embed("VPS Management Panel", desc)
        embed.add_field(
            name="📋 Quick Actions",
            value="Use the buttons below to manage your VPS",
            inline=False
        )
        
        return embed
    
    @discord.ui.button(label="▶️ Start", style=discord.ButtonStyle.success, custom_id="start")
    async def start_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                embed=create_error_embed("Access Denied", "This is not your panel."),
                ephemeral=True
            )
            return
        
        await interaction.response.defer()
        
        success, msg = await start_container(self.container_name)
        
        if success:
            update_vps_in_database(self.container_name, {"status": "running"})
            embed = create_success_embed("VPS Started", f"Container `{self.container_name}` is now running.")
        else:
            embed = create_error_embed("Start Failed", msg)
        
        await interaction.followup.send(embed=embed, ephemeral=True)
        
        # Update panel
        await interaction.message.edit(embed=await self.get_panel_embed(), view=self)
    
    @discord.ui.button(label="⏹️ Stop", style=discord.ButtonStyle.danger, custom_id="stop")
    async def stop_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                embed=create_error_embed("Access Denied", "This is not your panel."),
                ephemeral=True
            )
            return
        
        await interaction.response.defer()
        
        success, msg = await stop_container(self.container_name)
        
        if success:
            update_vps_in_database(self.container_name, {"status": "stopped"})
            embed = create_success_embed("VPS Stopped", f"Container `{self.container_name}` has been stopped.")
        else:
            embed = create_error_embed("Stop Failed", msg)
        
        await interaction.followup.send(embed=embed, ephemeral=True)
        
        # Update panel
        await interaction.message.edit(embed=await self.get_panel_embed(), view=self)
    
    @discord.ui.button(label="🔄 Reinstall", style=discord.ButtonStyle.danger, custom_id="reinstall")
    async def reinstall_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                embed=create_error_embed("Access Denied", "This is not your panel."),
                ephemeral=True
            )
            return
        
        # Show confirmation view
        confirm_view = ConfirmReinstallView(self.container_name, self.vps_data, self.user_id)
        
        embed = create_warning_embed(
            "Confirm Reinstall",
            f"⚠️ **WARNING:** This will completely wipe your VPS!\n\n"
            f"**Container:** `{self.container_name}`\n"
            f"All data will be permanently deleted and the VPS will be reinstalled with a fresh Ubuntu 22.04 image.\n\n"
            f"Are you sure you want to continue?"
        )
        
        await interaction.response.send_message(embed=embed, view=confirm_view, ephemeral=True)
    
    @discord.ui.button(label="🔐 SSH", style=discord.ButtonStyle.primary, custom_id="ssh")
    async def ssh_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                embed=create_error_embed("Access Denied", "This is not your panel."),
                ephemeral=True
            )
            return
        
        await interaction.response.defer(ephemeral=True)
        
        # Check if container is running
        status = await get_container_status(self.container_name)
        if status != "RUNNING":
            await interaction.followup.send(
                embed=create_error_embed("VPS Not Running", "Start your VPS first to generate SSH access."),
                ephemeral=True
            )
            return
        
        # Generate tmate session
        success, ssh_command = await generate_tmate_session(self.container_name)
        
        if success:
            # Send SSH command via DM
            try:
                dm_embed = create_success_embed(
                    "🔐 SSH Access Generated",
                    f"**Container:** `{self.container_name}`\n\n"
                    f"**SSH Command:**\n```\n{ssh_command}\n```\n\n"
                    f"⚠️ **Security Warning:**\n"
                    f"• Do NOT share this command with anyone\n"
                    f"• This session provides full access to your VPS\n"
                    f"• The session will remain active until you close it"
                )
                
                await interaction.user.send(embed=dm_embed)
                
                await interaction.followup.send(
                    embed=create_success_embed("SSH Command Sent", "Check your DMs for the SSH command!"),
                    ephemeral=True
                )
            except discord.Forbidden:
                await interaction.followup.send(
                    embed=create_error_embed(
                        "DM Failed",
                        f"Could not send DM. Please enable DMs from server members.\n\n"
                        f"**SSH Command:**\n```\n{ssh_command}\n```"
                    ),
                    ephemeral=True
                )
        else:
            await interaction.followup.send(
                embed=create_error_embed("SSH Generation Failed", ssh_command),
                ephemeral=True
            )
    
    @discord.ui.button(label="📊 Stats", style=discord.ButtonStyle.secondary, custom_id="stats")
    async def stats_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                embed=create_error_embed("Access Denied", "This is not your panel."),
                ephemeral=True
            )
            return
        
        await interaction.response.defer(ephemeral=True)
        
        # Get detailed stats
        status = await get_container_status(self.container_name)
        
        if status != "RUNNING":
            await interaction.followup.send(
                embed=create_warning_embed("VPS Not Running", "Start your VPS to view live statistics."),
                ephemeral=True
            )
            return
        
        cpu_pct = await get_container_cpu_pct(self.container_name)
        ram_pct = await get_container_ram_pct(self.container_name)
        memory_info = await get_container_memory_pretty(self.container_name)
        disk_info = await get_container_disk_pretty(self.container_name)
        
        stats_desc = f"**Container:** `{self.container_name}`\n\n"
        stats_desc += f"**CPU Usage:** {cpu_pct}%\n"
        stats_desc += f"**RAM Usage:** {ram_pct}%\n"
        stats_desc += f"**Memory:** {memory_info}\n"
        stats_desc += f"**Disk:** {disk_info}\n"
        
        embed = create_info_embed("📊 Live Statistics", stats_desc)
        
        await interaction.followup.send(embed=embed, ephemeral=True)
    
    @discord.ui.button(label="🔄 Refresh", style=discord.ButtonStyle.secondary, custom_id="refresh")
    async def refresh_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                embed=create_error_embed("Access Denied", "This is not your panel."),
                ephemeral=True
            )
            return
        
        await interaction.response.defer()
        
        # Update panel
        await interaction.message.edit(embed=await self.get_panel_embed(), view=self)
        
        await interaction.followup.send(
            embed=create_success_embed("Panel Refreshed", "Statistics updated!"),
            ephemeral=True
        )


class ConfirmStopAllView(discord.ui.View):
    """Confirmation view for stopping all VPS."""
    
    def __init__(self, user_id: int):
        super().__init__(timeout=60)
        self.user_id = user_id
    
    @discord.ui.button(label="⚠️ Stop All VPS", style=discord.ButtonStyle.danger)
    async def confirm_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                embed=create_error_embed("Access Denied", "Only the command invoker can confirm."),
                ephemeral=True
            )
            return
        
        await interaction.response.defer()
        
        # Stop all containers
        count = await stop_all_containers()
        
        # Update database
        data = load_vps_data()
        updated = 0
        for vps in data.get("vps", []):
            if vps.get("status") == "running":
                vps["status"] = "stopped"
                vps["suspended"] = False
                updated += 1
        save_vps_data(data)
        
        embed = create_success_embed(
            "All VPS Stopped",
            f"**Containers Stopped:** {count}\n"
            f"**Database Updated:** {updated} records\n\n"
            f"All VPS have been forcefully stopped."
        )
        
        await interaction.followup.send(embed=embed)
        self.stop()
    
    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                embed=create_error_embed("Access Denied", "Only the command invoker can cancel."),
                ephemeral=True
            )
            return
        
        await interaction.response.send_message(
            embed=create_info_embed("Cancelled", "Operation cancelled."),
            ephemeral=True
        )
        self.stop()


# ========================================
# BOT EVENTS
# ========================================

@bot.event
async def on_ready():
    """Called when bot is ready."""
    global BOT_START_TIME
    BOT_START_TIME = datetime.utcnow()
    
    logger.info(f"Bot logged in as {bot.user.name} (ID: {bot.user.id})")
    logger.info(f"Connected to {len(bot.guilds)} guilds")
    
    # Set presence
    await bot.change_presence(
        activity=discord.Activity(
            type=discord.ActivityType.watching,
            name="Managing VPS"
        )
    )
    
    # Start background tasks
    bot.loop.create_task(cpu_monitor_task(bot))
    bot.loop.create_task(vps_monitor_task(bot))
    
    logger.info("Background monitoring tasks started")
    logger.info("Bot is ready!")


# ========================================
# USER COMMANDS
# ========================================

@bot.command(name="ping")
async def ping_command(ctx):
    """Check bot latency."""
    latency_ms = round(bot.latency * 1000, 2)
    
    embed = create_success_embed(
        "🏓 Pong!",
        f"**Latency:** {latency_ms}ms"
    )
    
    await ctx.send(embed=embed)


@bot.command(name="uptime")
async def uptime_command(ctx):
    """Show host and bot uptime."""
    # Get host uptime
    host_uptime = await get_host_uptime()
    
    # Calculate bot uptime
    if BOT_START_TIME:
        bot_uptime_delta = datetime.utcnow() - BOT_START_TIME
        days = bot_uptime_delta.days
        hours, remainder = divmod(bot_uptime_delta.seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        bot_uptime = f"{days}d {hours}h {minutes}m {seconds}s"
    else:
        bot_uptime = "Unknown"
    
    embed = create_info_embed(
        "⏱️ Uptime Information",
        f"**Host Uptime:** {host_uptime}\n"
        f"**Bot Uptime:** {bot_uptime}"
    )
    
    await ctx.send(embed=embed)


@bot.command(name="myvps", aliases=["vps"])
async def myvps_command(ctx):
    """Show all VPS owned by the user."""
    user_vps = get_user_vps_list(ctx.author.id)
    
    if not user_vps:
        embed = create_info_embed(
            "No VPS Found",
            "You don't have any VPS yet. Contact an administrator to deploy one."
        )
        await ctx.send(embed=embed)
        return
    
    # Build VPS list
    desc = f"You have **{len(user_vps)}** VPS:\n\n"
    
    for idx, vps in enumerate(user_vps, 1):
        container_name = vps.get("container_name", "Unknown")
        status = vps.get("status", "unknown")
        suspended = vps.get("suspended", False)
        ram_gb = vps.get("ram_gb", "?")
        cpu_cores = vps.get("cpu_cores", "?")
        disk_gb = vps.get("disk_gb", "?")
        
        status_emoji = "🟢" if status == "running" else "🔴"
        if suspended:
            status_emoji = "🟡"
            status = "suspended"
        
        desc += f"**{idx}.** `{container_name}`\n"
        desc += f"   {status_emoji} Status: {status.upper()}\n"
        desc += f"   💾 {ram_gb}GB RAM | {cpu_cores} CPU | {disk_gb}GB Disk\n\n"
    
    desc += f"Use `,panel` to manage your VPS."
    
    embed = create_info_embed("📦 Your VPS", desc)
    
    await ctx.send(embed=embed)


@bot.command(name="panel", aliases=["manage"])
async def panel_command(ctx, user: Optional[discord.Member] = None):
    """Open VPS management panel."""
    main_admin_id = int(os.getenv("MAIN_ADMIN_ID", "0"))
    
    # Check if admin is viewing someone else's VPS
    if user and user.id != ctx.author.id:
        if not is_user_admin(ctx.author.id, main_admin_id):
            await ctx.send(embed=create_error_embed("Access Denied", "Only admins can view other users' VPS."))
            return
        target_user_id = user.id
    else:
        target_user_id = ctx.author.id
    
    # Get user's VPS
    user_vps = get_user_vps_list(target_user_id)
    
    if not user_vps:
        embed = create_info_embed(
            "No VPS Found",
            "This user doesn't have any VPS yet."
        )
        await ctx.send(embed=embed)
        return
    
    # If only one VPS, show panel directly
    if len(user_vps) == 1:
        vps = user_vps[0]
        container_name = vps.get("container_name")
        
        panel = VPSManagementPanel(container_name, vps, ctx.author.id, is_shared=False)
        embed = await panel.get_panel_embed()
        
        await ctx.send(embed=embed, view=panel)
    else:
        # Multiple VPS - show selection (for now, just show first one)
        # TODO: Implement dropdown selection
        vps = user_vps[0]
        container_name = vps.get("container_name")
        
        panel = VPSManagementPanel(container_name, vps, ctx.author.id, is_shared=False)
        embed = await panel.get_panel_embed()
        
        await ctx.send(embed=embed, view=panel)


# Typo alias
@bot.command(name="mangage", hidden=True)
async def mangage_typo(ctx):
    """Handle common typo."""
    embed = create_info_embed(
        "Did you mean `,panel`?",
        "Use `,panel` to manage your VPS."
    )
    await ctx.send(embed=embed)


# ========================================
# ADMIN COMMANDS - VPS DEPLOYMENT
# ========================================

@bot.command(name="deploy")
@is_admin()
async def deploy_command(ctx, ram_gb: int, cpu_cores: int, disk_gb: int, user: discord.Member):
    """
    Deploy a new VPS for a user.
    Usage: ,deploy <ram_gb> <cpu_cores> <disk_gb> @user
    """
    # Validate inputs
    if ram_gb < 1 or ram_gb > 128:
        await ctx.send(embed=create_error_embed("Invalid RAM", "RAM must be between 1 and 128 GB."))
        return
    
    if cpu_cores < 1 or cpu_cores > 32:
        await ctx.send(embed=create_error_embed("Invalid CPU", "CPU cores must be between 1 and 32."))
        return
    
    if disk_gb < 5 or disk_gb > 500:
        await ctx.send(embed=create_error_embed("Invalid Disk", "Disk must be between 5 and 500 GB."))
        return
    
    # Generate container name
    container_name = generate_container_name(user.id)
    
    # Send initial message
    embed = create_info_embed(
        "🚀 Deploying VPS",
        f"**User:** {user.mention}\n"
        f"**Container:** `{container_name}`\n"
        f"**Specs:** {ram_gb}GB RAM | {cpu_cores} CPU | {disk_gb}GB Disk\n\n"
        f"⏳ Please wait, this may take a few minutes..."
    )
    status_msg = await ctx.send(embed=embed)
    
    # Create container
    success, msg = await create_vps_container(container_name, ram_gb, cpu_cores, disk_gb)
    
    if not success:
        await status_msg.edit(embed=create_error_embed("Deployment Failed", msg))
        return
    
    # Save to database
    vps_data = {
        "container_name": container_name,
        "owner_id": user.id,
        "ram_gb": ram_gb,
        "cpu_cores": cpu_cores,
        "disk_gb": disk_gb,
        "status": "running",
        "suspended": False,
        "created_at": datetime.utcnow().isoformat(),
        "suspension_history": [],
        "shared_with": []
    }
    
    add_vps_to_database(vps_data)
    
    # Update status message
    embed = create_success_embed(
        "✅ VPS Deployed Successfully",
        f"**User:** {user.mention}\n"
        f"**Container:** `{container_name}`\n"
        f"**Specs:** {ram_gb}GB RAM | {cpu_cores} CPU | {disk_gb}GB Disk\n"
        f"**Status:** Running\n\n"
        f"The user has been notified via DM."
    )
    await status_msg.edit(embed=embed)
    
    # Send DM to user
    try:
        dm_embed = create_success_embed(
            "🎉 Your VPS is Ready!",
            f"**Container:** `{container_name}`\n"
            f"**Specs:** {ram_gb}GB RAM | {cpu_cores} CPU | {disk_gb}GB Disk\n\n"
            f"**Getting Started:**\n"
            f"• Use `,panel` to manage your VPS\n"
            f"• Use `,myvps` to view all your VPS\n"
            f"• Click the 🔐 SSH button in the panel to get terminal access\n\n"
            f"Your VPS is running Ubuntu 22.04 with essential tools pre-installed."
        )
        await user.send(embed=dm_embed)
    except discord.Forbidden:
        logger.warning(f"Could not DM user {user.id}")


@bot.command(name="remove-vps")
@is_admin()
async def remove_vps_command(ctx, user: discord.Member, vps_number: int = 1, *, reason: str = "No reason provided"):
    """
    Remove a user's VPS.
    Usage: ,remove-vps @user <vps_number> [reason]
    """
    # Get user's VPS
    user_vps = get_user_vps_list(user.id)
    
    if not user_vps:
        await ctx.send(embed=create_error_embed("No VPS Found", f"{user.mention} doesn't have any VPS."))
        return
    
    if vps_number < 1 or vps_number > len(user_vps):
        await ctx.send(embed=create_error_embed("Invalid VPS Number", f"User has {len(user_vps)} VPS. Choose 1-{len(user_vps)}."))
        return
    
    vps = user_vps[vps_number - 1]
    container_name = vps.get("container_name")
    
    # Delete container
    success, msg = await delete_container(container_name)
    
    if not success:
        await ctx.send(embed=create_error_embed("Deletion Failed", msg))
        return
    
    # Remove from database
    remove_vps_from_database(container_name)
    
    # Send confirmation
    embed = create_success_embed(
        "VPS Removed",
        f"**Container:** `{container_name}`\n"
        f"**Owner:** {user.mention}\n"
        f"**Reason:** {reason}\n\n"
        f"The user has been notified."
    )
    await ctx.send(embed=embed)
    
    # Notify user
    try:
        dm_embed = create_warning_embed(
            "VPS Removed",
            f"**Container:** `{container_name}`\n"
            f"**Reason:** {reason}\n\n"
            f"Your VPS has been removed by an administrator."
        )
        await user.send(embed=dm_embed)
    except discord.Forbidden:
        logger.warning(f"Could not DM user {user.id}")


# ========================================
# ADMIN COMMANDS - SUSPENSION SYSTEM
# ========================================

@bot.command(name="suspend-vps")
@is_admin()
async def suspend_vps_command(ctx, container_name: str, *, reason: str = "No reason provided"):
    """
    Suspend a VPS.
    Usage: ,suspend-vps <container_name> [reason]
    """
    # Get VPS data
    vps = get_vps_by_container_name(container_name)
    
    if not vps:
        await ctx.send(embed=create_error_embed("VPS Not Found", f"No VPS with container name `{container_name}`."))
        return
    
    if vps.get("suspended"):
        await ctx.send(embed=create_warning_embed("Already Suspended", f"VPS `{container_name}` is already suspended."))
        return
    
    # Stop container
    success, msg = await stop_container(container_name)
    
    if not success:
        await ctx.send(embed=create_error_embed("Suspension Failed", msg))
        return
    
    # Update database
    suspension_event = {
        "timestamp": datetime.utcnow().isoformat(),
        "reason": reason,
        "by": str(ctx.author.id)
    }
    
    updates = {
        "status": "suspended",
        "suspended": True
    }
    
    vps["suspension_history"] = vps.get("suspension_history", [])
    vps["suspension_history"].append(suspension_event)
    updates["suspension_history"] = vps["suspension_history"]
    
    update_vps_in_database(container_name, updates)
    
    # Send confirmation
    embed = create_success_embed(
        "VPS Suspended",
        f"**Container:** `{container_name}`\n"
        f"**Reason:** {reason}\n"
        f"**Suspended By:** {ctx.author.mention}\n\n"
        f"The owner has been notified."
    )
    await ctx.send(embed=embed)
    
    # Notify owner
    try:
        owner_id = vps.get("owner_id")
        user = await bot.fetch_user(owner_id)
        
        dm_embed = create_warning_embed(
            "VPS Suspended",
            f"**Container:** `{container_name}`\n"
            f"**Reason:** {reason}\n\n"
            f"Your VPS has been suspended by an administrator. "
            f"Please contact staff for more information."
        )
        await user.send(embed=dm_embed)
    except Exception as e:
        logger.error(f"Could not notify user {owner_id}: {e}")


@bot.command(name="unsuspend-vps")
@is_admin()
async def unsuspend_vps_command(ctx, container_name: str):
    """
    Unsuspend a VPS.
    Usage: ,unsuspend-vps <container_name>
    """
    # Get VPS data
    vps = get_vps_by_container_name(container_name)
    
    if not vps:
        await ctx.send(embed=create_error_embed("VPS Not Found", f"No VPS with container name `{container_name}`."))
        return
    
    if not vps.get("suspended"):
        await ctx.send(embed=create_warning_embed("Not Suspended", f"VPS `{container_name}` is not suspended."))
        return
    
    # Start container
    success, msg = await start_container(container_name)
    
    if not success:
        await ctx.send(embed=create_error_embed("Unsuspension Failed", msg))
        return
    
    # Update database
    updates = {
        "status": "running",
        "suspended": False
    }
    
    update_vps_in_database(container_name, updates)
    
    # Send confirmation
    embed = create_success_embed(
        "VPS Unsuspended",
        f"**Container:** `{container_name}`\n"
        f"**Unsuspended By:** {ctx.author.mention}\n\n"
        f"The VPS is now running."
    )
    await ctx.send(embed=embed)
    
    # Notify owner
    try:
        owner_id = vps.get("owner_id")
        user = await bot.fetch_user(owner_id)
        
        dm_embed = create_success_embed(
            "VPS Unsuspended",
            f"**Container:** `{container_name}`\n\n"
            f"Your VPS has been unsuspended and is now running."
        )
        await user.send(embed=dm_embed)
    except Exception as e:
        logger.error(f"Could not notify user {owner_id}: {e}")


@bot.command(name="suspension-logs")
@is_admin()
async def suspension_logs_command(ctx, container_name: Optional[str] = None):
    """
    View suspension logs.
    Usage: ,suspension-logs [container_name]
    """
    data = load_vps_data()
    
    if container_name:
        # Show logs for specific VPS
        vps = get_vps_by_container_name(container_name)
        
        if not vps:
            await ctx.send(embed=create_error_embed("VPS Not Found", f"No VPS with container name `{container_name}`."))
            return
        
        history = vps.get("suspension_history", [])
        
        if not history:
            await ctx.send(embed=create_info_embed("No Suspensions", f"VPS `{container_name}` has never been suspended."))
            return
        
        # Show last 10 events
        desc = f"**Container:** `{container_name}`\n"
        desc += f"**Owner:** <@{vps.get('owner_id')}>\n\n"
        desc += f"**Suspension History (Last 10):**\n\n"
        
        for event in history[-10:]:
            timestamp = event.get("timestamp", "Unknown")
            reason = event.get("reason", "No reason")
            by = event.get("by", "Unknown")
            
            # Parse timestamp
            try:
                dt = datetime.fromisoformat(timestamp)
                time_str = dt.strftime("%Y-%m-%d %H:%M UTC")
            except:
                time_str = timestamp
            
            desc += f"**{time_str}**\n"
            desc += f"├ Reason: {reason}\n"
            desc += f"└ By: <@{by}>\n\n"
        
        embed = create_info_embed("📋 Suspension Logs", desc)
        await ctx.send(embed=embed)
    
    else:
        # Show global suspension logs
        all_suspensions = []
        
        for vps in data.get("vps", []):
            container = vps.get("container_name")
            owner_id = vps.get("owner_id")
            history = vps.get("suspension_history", [])
            
            for event in history:
                all_suspensions.append({
                    "container": container,
                    "owner_id": owner_id,
                    "timestamp": event.get("timestamp"),
                    "reason": event.get("reason"),
                    "by": event.get("by")
                })
        
        if not all_suspensions:
            await ctx.send(embed=create_info_embed("No Suspensions", "No suspension events recorded."))
            return
        
        # Sort by timestamp (newest first)
        all_suspensions.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
        
        # Show last 15
        desc = "**Recent Suspension Events (Last 15):**\n\n"
        
        for event in all_suspensions[:15]:
            timestamp = event.get("timestamp", "Unknown")
            
            try:
                dt = datetime.fromisoformat(timestamp)
                time_str = dt.strftime("%Y-%m-%d %H:%M UTC")
            except:
                time_str = timestamp
            
            desc += f"**{time_str}**\n"
            desc += f"├ Container: `{event.get('container')}`\n"
            desc += f"├ Owner: <@{event.get('owner_id')}>\n"
            desc += f"├ Reason: {event.get('reason')}\n"
            desc += f"└ By: <@{event.get('by')}>\n\n"
        
        embed = create_info_embed("📋 Global Suspension Logs", desc)
        await ctx.send(embed=embed)


# ========================================
# ADMIN COMMANDS - RESOURCE MANAGEMENT
# ========================================

@bot.command(name="resize-vps")
@is_admin()
async def resize_vps_command(ctx, container_name: str, ram_gb: Optional[int] = None, 
                             cpu_cores: Optional[int] = None, disk_gb: Optional[int] = None):
    """
    Resize VPS resources.
    Usage: ,resize-vps <container_name> [ram_gb] [cpu_cores] [disk_gb]
    """
    if not any([ram_gb, cpu_cores, disk_gb]):
        await ctx.send(embed=create_error_embed("No Changes", "Specify at least one resource to resize."))
        return
    
    # Check if VPS exists
    vps = get_vps_by_container_name(container_name)
    if not vps:
        await ctx.send(embed=create_error_embed("VPS Not Found", f"No VPS with container name `{container_name}`."))
        return
    
    # Resize
    success, msg = await resize_container_resources(container_name, ram_gb, cpu_cores, disk_gb)
    
    if not success:
        await ctx.send(embed=create_error_embed("Resize Failed", msg))
        return
    
    # Update database
    updates = {}
    if ram_gb:
        updates["ram_gb"] = ram_gb
    if cpu_cores:
        updates["cpu_cores"] = cpu_cores
    if disk_gb:
        updates["disk_gb"] = disk_gb
    
    update_vps_in_database(container_name, updates)
    
    # Send confirmation
    changes = []
    if ram_gb:
        changes.append(f"RAM: {ram_gb}GB")
    if cpu_cores:
        changes.append(f"CPU: {cpu_cores} cores")
    if disk_gb:
        changes.append(f"Disk: {disk_gb}GB")
    
    embed = create_success_embed(
        "VPS Resized",
        f"**Container:** `{container_name}`\n"
        f"**Changes:** {', '.join(changes)}\n\n"
        f"{msg}"
    )
    await ctx.send(embed=embed)


@bot.command(name="add-resources")
@is_admin()
async def add_resources_command(ctx, container_name: str, ram_add: Optional[int] = None,
                                cpu_add: Optional[int] = None, disk_add: Optional[int] = None):
    """
    Add resources to existing VPS.
    Usage: ,add-resources <container_name> [ram_add] [cpu_add] [disk_add]
    """
    if not any([ram_add, cpu_add, disk_add]):
        await ctx.send(embed=create_error_embed("No Changes", "Specify at least one resource to add."))
        return
    
    # Get current VPS data
    vps = get_vps_by_container_name(container_name)
    if not vps:
        await ctx.send(embed=create_error_embed("VPS Not Found", f"No VPS with container name `{container_name}`."))
        return
    
    # Calculate new values
    new_ram = vps.get("ram_gb", 0) + (ram_add or 0)
    new_cpu = vps.get("cpu_cores", 0) + (cpu_add or 0)
    new_disk = vps.get("disk_gb", 0) + (disk_add or 0)
    
    # Resize
    success, msg = await resize_container_resources(
        container_name,
        new_ram if ram_add else None,
        new_cpu if cpu_add else None,
        new_disk if disk_add else None
    )
    
    if not success:
        await ctx.send(embed=create_error_embed("Resource Addition Failed", msg))
        return
    
    # Update database
    updates = {}
    if ram_add:
        updates["ram_gb"] = new_ram
    if cpu_add:
        updates["cpu_cores"] = new_cpu
    if disk_add:
        updates["disk_gb"] = new_disk
    
    update_vps_in_database(container_name, updates)
    
    # Send confirmation
    changes = []
    if ram_add:
        changes.append(f"RAM: +{ram_add}GB → {new_ram}GB")
    if cpu_add:
        changes.append(f"CPU: +{cpu_add} → {new_cpu} cores")
    if disk_add:
        changes.append(f"Disk: +{disk_add}GB → {new_disk}GB")
    
    embed = create_success_embed(
        "Resources Added",
        f"**Container:** `{container_name}`\n"
        f"**Changes:**\n" + "\n".join(f"• {c}" for c in changes)
    )
    await ctx.send(embed=embed)


# ========================================
# ADMIN COMMANDS - BACKUP & SNAPSHOTS
# ========================================

@bot.command(name="backup-vps")
@is_admin()
async def backup_vps_command(ctx, container_name: str):
    """
    Create a snapshot backup of a VPS.
    Usage: ,backup-vps <container_name>
    """
    # Check if VPS exists
    if not await container_exists(container_name):
        await ctx.send(embed=create_error_embed("VPS Not Found", f"Container `{container_name}` does not exist."))
        return
    
    # Generate snapshot name with timestamp
    timestamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    snapshot_name = f"backup-{timestamp}"
    
    # Create snapshot
    success, msg = await create_snapshot(container_name, snapshot_name)
    
    if success:
        embed = create_success_embed(
            "Backup Created",
            f"**Container:** `{container_name}`\n"
            f"**Snapshot:** `{snapshot_name}`\n\n"
            f"Use `,restore-vps {container_name} {snapshot_name}` to restore."
        )
    else:
        embed = create_error_embed("Backup Failed", msg)
    
    await ctx.send(embed=embed)


@bot.command(name="restore-vps")
@is_admin()
async def restore_vps_command(ctx, container_name: str, snapshot_name: str):
    """
    Restore a VPS from snapshot.
    Usage: ,restore-vps <container_name> <snapshot_name>
    """
    # Restore snapshot
    success, msg = await restore_snapshot(container_name, snapshot_name)
    
    if success:
        embed = create_success_embed(
            "VPS Restored",
            f"**Container:** `{container_name}`\n"
            f"**Snapshot:** `{snapshot_name}`\n\n"
            f"VPS has been restored to the snapshot state."
        )
    else:
        embed = create_error_embed("Restore Failed", msg)
    
    await ctx.send(embed=embed)


@bot.command(name="snapshots")
@is_admin()
async def snapshots_command(ctx, container_name: str):
    """
    List all snapshots for a VPS.
    Usage: ,snapshots <container_name>
    """
    # Get snapshots
    snapshots = await list_snapshots(container_name)
    
    if not snapshots:
        await ctx.send(embed=create_info_embed("No Snapshots", f"Container `{container_name}` has no snapshots."))
        return
    
    desc = f"**Container:** `{container_name}`\n\n"
    desc += f"**Available Snapshots ({len(snapshots)}):**\n\n"
    
    for idx, snapshot in enumerate(snapshots, 1):
        desc += f"{idx}. `{snapshot}`\n"
    
    desc += f"\nUse `,restore-vps {container_name} <snapshot_name>` to restore."
    
    embed = create_info_embed("📸 Snapshots", desc)
    await ctx.send(embed=embed)


# ========================================
# ADMIN COMMANDS - STOP ALL VPS
# ========================================

@bot.command(name="stop-all-vps")
@is_admin()
async def stop_all_vps_command(ctx):
    """
    Stop all running VPS (with confirmation).
    Usage: ,stop-all-vps
    """
    confirm_view = ConfirmStopAllView(ctx.author.id)
    
    embed = create_warning_embed(
        "⚠️ Confirm Stop All VPS",
        "This will forcefully stop **ALL** running VPS containers.\n\n"
        "Are you sure you want to continue?"
    )
    
    await ctx.send(embed=embed, view=confirm_view)


# ========================================
# VPS SHARING COMMANDS
# ========================================

@bot.command(name="share")
async def share_command(ctx, user: discord.Member, vps_number: int = 1):
    """
    Share your VPS with another user.
    Usage: ,share @user [vps_number]
    """
    # Get user's VPS
    user_vps = get_user_vps_list(ctx.author.id)
    
    if not user_vps:
        await ctx.send(embed=create_error_embed("No VPS Found", "You don't have any VPS to share."))
        return
    
    if vps_number < 1 or vps_number > len(user_vps):
        await ctx.send(embed=create_error_embed("Invalid VPS Number", f"You have {len(user_vps)} VPS. Choose 1-{len(user_vps)}."))
        return
    
    vps = user_vps[vps_number - 1]
    container_name = vps.get("container_name")
    
    # Check if already shared
    shared_with = vps.get("shared_with", [])
    if user.id in shared_with:
        await ctx.send(embed=create_warning_embed("Already Shared", f"VPS `{container_name}` is already shared with {user.mention}."))
        return
    
    # Add to shared list
    shared_with.append(user.id)
    update_vps_in_database(container_name, {"shared_with": shared_with})
    
    # Confirm
    embed = create_success_embed(
        "VPS Shared",
        f"**Container:** `{container_name}`\n"
        f"**Shared With:** {user.mention}\n\n"
        f"They can now use `,shared-panel @{ctx.author.name} {vps_number}` to access the panel."
    )
    await ctx.send(embed=embed)
    
    # Notify shared user
    try:
        dm_embed = create_info_embed(
            "VPS Shared With You",
            f"**Owner:** {ctx.author.mention}\n"
            f"**Container:** `{container_name}`\n\n"
            f"You now have access to this VPS!\n"
            f"Use `,shared-panel @{ctx.author.name} {vps_number}` to manage it."
        )
        await user.send(embed=dm_embed)
    except discord.Forbidden:
        logger.warning(f"Could not DM user {user.id}")


@bot.command(name="unshare")
async def unshare_command(ctx, user: discord.Member, vps_number: int = 1):
    """
    Revoke VPS access from a user.
    Usage: ,unshare @user [vps_number]
    """
    # Get user's VPS
    user_vps = get_user_vps_list(ctx.author.id)
    
    if not user_vps:
        await ctx.send(embed=create_error_embed("No VPS Found", "You don't have any VPS."))
        return
    
    if vps_number < 1 or vps_number > len(user_vps):
        await ctx.send(embed=create_error_embed("Invalid VPS Number", f"You have {len(user_vps)} VPS. Choose 1-{len(user_vps)}."))
        return
    
    vps = user_vps[vps_number - 1]
    container_name = vps.get("container_name")
    
    # Remove from shared list
    shared_with = vps.get("shared_with", [])
    if user.id not in shared_with:
        await ctx.send(embed=create_warning_embed("Not Shared", f"VPS `{container_name}` is not shared with {user.mention}."))
        return
    
    shared_with.remove(user.id)
    update_vps_in_database(container_name, {"shared_with": shared_with})
    
    # Confirm
    embed = create_success_embed(
        "VPS Unshared",
        f"**Container:** `{container_name}`\n"
        f"**Removed Access:** {user.mention}\n\n"
        f"They can no longer access this VPS."
    )
    await ctx.send(embed=embed)


@bot.command(name="shared-panel")
async def shared_panel_command(ctx, owner: discord.Member, vps_number: int = 1):
    """
    Access a VPS shared with you.
    Usage: ,shared-panel @owner [vps_number]
    """
    # Get owner's VPS
    owner_vps = get_user_vps_list(owner.id)
    
    if not owner_vps:
        await ctx.send(embed=create_error_embed("No VPS Found", f"{owner.mention} doesn't have any VPS."))
        return
    
    if vps_number < 1 or vps_number > len(owner_vps):
        await ctx.send(embed=create_error_embed("Invalid VPS Number", f"Owner has {len(owner_vps)} VPS. Choose 1-{len(owner_vps)}."))
        return
    
    vps = owner_vps[vps_number - 1]
    container_name = vps.get("container_name")
    
    # Check if shared with this user
    shared_with = vps.get("shared_with", [])
    if ctx.author.id not in shared_with:
        await ctx.send(embed=create_error_embed("Access Denied", "This VPS is not shared with you."))
        return
    
    # Show panel (with limited access)
    panel = VPSManagementPanel(container_name, vps, ctx.author.id, is_shared=True)
    embed = await panel.get_panel_embed()
    
    await ctx.send(embed=embed, view=panel)


# ========================================
# SERVER STATS & INFO COMMANDS
# ========================================

@bot.command(name="serverstats")
@is_admin()
async def serverstats_command(ctx):
    """
    Show server-wide VPS statistics.
    Usage: ,serverstats
    """
    data = load_vps_data()
    all_vps = data.get("vps", [])
    
    if not all_vps:
        await ctx.send(embed=create_info_embed("No VPS", "No VPS have been deployed yet."))
        return
    
    # Calculate stats
    total_vps = len(all_vps)
    unique_owners = len(set(vps.get("owner_id") for vps in all_vps))
    
    running = sum(1 for vps in all_vps if vps.get("status") == "running")
    stopped = sum(1 for vps in all_vps if vps.get("status") == "stopped")
    suspended = sum(1 for vps in all_vps if vps.get("suspended", False))
    
    total_ram = sum(vps.get("ram_gb", 0) for vps in all_vps)
    total_cpu = sum(vps.get("cpu_cores", 0) for vps in all_vps)
    total_disk = sum(vps.get("disk_gb", 0) for vps in all_vps)
    
    desc = f"**Total VPS:** {total_vps}\n"
    desc += f"**Unique Users:** {unique_owners}\n\n"
    
    desc += f"**Status Distribution:**\n"
    desc += f"├ 🟢 Running: {running}\n"
    desc += f"├ 🔴 Stopped: {stopped}\n"
    desc += f"└ 🟡 Suspended: {suspended}\n\n"
    
    desc += f"**Total Allocated Resources:**\n"
    desc += f"├ RAM: {total_ram} GB\n"
    desc += f"├ CPU: {total_cpu} cores\n"
    desc += f"└ Disk: {total_disk} GB\n"
    
    embed = create_info_embed("📊 Server Statistics", desc)
    
    await ctx.send(embed=embed)


@bot.command(name="userinfo")
@is_admin()
async def userinfo_command(ctx, user: discord.Member):
    """
    Show VPS information for a specific user.
    Usage: ,userinfo @user
    """
    user_vps = get_user_vps_list(user.id)
    
    if not user_vps:
        await ctx.send(embed=create_info_embed("No VPS", f"{user.mention} doesn't have any VPS."))
        return
    
    # Calculate user stats
    total_vps = len(user_vps)
    running = sum(1 for vps in user_vps if vps.get("status") == "running")
    stopped = sum(1 for vps in user_vps if vps.get("status") == "stopped")
    suspended = sum(1 for vps in user_vps if vps.get("suspended", False))
    
    total_ram = sum(vps.get("ram_gb", 0) for vps in user_vps)
    total_cpu = sum(vps.get("cpu_cores", 0) for vps in user_vps)
    total_disk = sum(vps.get("disk_gb", 0) for vps in user_vps)
    
    desc = f"**User:** {user.mention}\n"
    desc += f"**User ID:** {user.id}\n\n"
    
    desc += f"**VPS Count:** {total_vps}\n"
    desc += f"├ 🟢 Running: {running}\n"
    desc += f"├ 🔴 Stopped: {stopped}\n"
    desc += f"└ 🟡 Suspended: {suspended}\n\n"
    
    desc += f"**Total Resources:**\n"
    desc += f"├ RAM: {total_ram} GB\n"
    desc += f"├ CPU: {total_cpu} cores\n"
    desc += f"└ Disk: {total_disk} GB\n\n"
    
    desc += f"**VPS List:**\n"
    for idx, vps in enumerate(user_vps[:5], 1):  # Show first 5
        container = vps.get("container_name")
        status = vps.get("status", "unknown")
        status_emoji = "🟢" if status == "running" else "🔴"
        if vps.get("suspended"):
            status_emoji = "🟡"
        desc += f"{idx}. {status_emoji} `{container}`\n"
    
    if len(user_vps) > 5:
        desc += f"\n... and {len(user_vps) - 5} more"
    
    embed = create_info_embed("👤 User Information", desc)
    
    await ctx.send(embed=embed)


@bot.command(name="vpsinfo")
@is_admin()
async def vpsinfo_command(ctx, container_name: Optional[str] = None):
    """
    Show detailed VPS information.
    Usage: ,vpsinfo [container_name]
    """
    if container_name:
        # Show specific VPS info
        vps = get_vps_by_container_name(container_name)
        
        if not vps:
            await ctx.send(embed=create_error_embed("VPS Not Found", f"No VPS with container name `{container_name}`."))
            return
        
        owner_id = vps.get("owner_id")
        created_at = vps.get("created_at", "Unknown")
        
        try:
            dt = datetime.fromisoformat(created_at)
            created_str = dt.strftime("%Y-%m-%d %H:%M UTC")
        except:
            created_str = created_at
        
        desc = f"**Container:** `{container_name}`\n"
        desc += f"**Owner:** <@{owner_id}>\n"
        desc += f"**Created:** {created_str}\n\n"
        
        desc += f"**Resources:**\n"
        desc += f"├ RAM: {vps.get('ram_gb')} GB\n"
        desc += f"├ CPU: {vps.get('cpu_cores')} cores\n"
        desc += f"└ Disk: {vps.get('disk_gb')} GB\n\n"
        
        desc += f"**Status:** {vps.get('status', 'unknown').upper()}\n"
        desc += f"**Suspended:** {'Yes' if vps.get('suspended') else 'No'}\n\n"
        
        shared_with = vps.get("shared_with", [])
        if shared_with:
            desc += f"**Shared With ({len(shared_with)}):**\n"
            for user_id in shared_with[:5]:
                desc += f"• <@{user_id}>\n"
            if len(shared_with) > 5:
                desc += f"... and {len(shared_with) - 5} more\n"
        else:
            desc += f"**Shared With:** None\n"
        
        embed = create_info_embed("🖥️ VPS Information", desc)
        await ctx.send(embed=embed)
    
    else:
        # List all VPS
        data = load_vps_data()
        all_vps = data.get("vps", [])
        
        if not all_vps:
            await ctx.send(embed=create_info_embed("No VPS", "No VPS have been deployed yet."))
            return
        
        desc = f"**Total VPS:** {len(all_vps)}\n\n"
        
        for idx, vps in enumerate(all_vps[:15], 1):  # Show first 15
            container = vps.get("container_name")
            owner_id = vps.get("owner_id")
            status = vps.get("status", "unknown")
            
            status_emoji = "🟢" if status == "running" else "🔴"
            if vps.get("suspended"):
                status_emoji = "🟡"
            
            desc += f"{idx}. {status_emoji} `{container}` - <@{owner_id}>\n"
        
        if len(all_vps) > 15:
            desc += f"\n... and {len(all_vps) - 15} more\n"
        
        desc += f"\nUse `,vpsinfo <container_name>` for detailed info."
        
        embed = create_info_embed("📋 All VPS", desc)
        await ctx.send(embed=embed)


@bot.command(name="stats")
async def stats_alias_command(ctx):
    """Alias for serverstats (admin only)."""
    main_admin_id = int(os.getenv("MAIN_ADMIN_ID", "0"))
    
    if is_user_admin(ctx.author.id, main_admin_id):
        await serverstats_command(ctx)
    else:
        await ctx.send(embed=create_error_embed("Admin Only", "This command is for administrators only."))


# ========================================
# CPU MONITOR CONTROL COMMANDS
# ========================================

@bot.command(name="cpu-monitor")
@is_admin()
async def cpu_monitor_command(ctx, action: str):
    """
    Control CPU monitor.
    Usage: ,cpu-monitor <status|enable|disable>
    """
    global CPU_MONITOR_ENABLED
    
    action = action.lower()
    
    if action == "status":
        status = "Enabled" if CPU_MONITOR_ENABLED else "Disabled"
        threshold = os.getenv("CPU_THRESHOLD", "90.0")
        
        embed = create_info_embed(
            "CPU Monitor Status",
            f"**Status:** {status}\n"
            f"**Threshold:** {threshold}%\n\n"
            f"The CPU monitor checks host CPU usage every 60 seconds.\n"
            f"If usage exceeds the threshold, all VPS will be stopped."
        )
        await ctx.send(embed=embed)
    
    elif action == "enable":
        CPU_MONITOR_ENABLED = True
        await ctx.send(embed=create_success_embed("CPU Monitor Enabled", "Host CPU monitoring is now active."))
    
    elif action == "disable":
        CPU_MONITOR_ENABLED = False
        await ctx.send(embed=create_warning_embed("CPU Monitor Disabled", "Host CPU monitoring is now inactive."))
    
    else:
        await ctx.send(embed=create_error_embed("Invalid Action", "Use: status, enable, or disable"))


# ========================================
# NETWORK, PROCESS & LOG COMMANDS
# ========================================

@bot.command(name="vps-net")
@is_admin()
async def vps_net_command(ctx, container_name: str, action: str, value: Optional[str] = None):
    """
    Manage VPS network.
    Usage: ,vps-net <container> list
           ,vps-net <container> limit <value>
    """
    if not await container_exists(container_name):
        await ctx.send(embed=create_error_embed("VPS Not Found", f"Container `{container_name}` does not exist."))
        return
    
    if action == "list":
        # Show network info
        code, stdout, stderr = await run_lxc_command([
            "exec", container_name, "--", "ip", "addr"
        ], timeout=10)
        
        if code == 0:
            output = truncate_text(stdout, 1800)
            embed = create_info_embed(
                f"Network Info: {container_name}",
                f"```\n{output}\n```"
            )
        else:
            embed = create_error_embed("Command Failed", stderr)
        
        await ctx.send(embed=embed)
    
    elif action == "limit":
        if not value:
            await ctx.send(embed=create_error_embed("Missing Value", "Specify bandwidth limit (e.g., 10Mbit)"))
            return
        
        # Set bandwidth limit
        code1, _, stderr1 = await run_lxc_command([
            "config", "device", "set", container_name,
            "eth0", "limits.egress", value
        ])
        
        code2, _, stderr2 = await run_lxc_command([
            "config", "device", "set", container_name,
            "eth0", "limits.ingress", value
        ])
        
        if code1 == 0 and code2 == 0:
            embed = create_success_embed(
                "Bandwidth Limit Set",
                f"**Container:** `{container_name}`\n"
                f"**Limit:** {value}"
            )
        else:
            embed = create_error_embed("Failed to Set Limit", f"{stderr1}\n{stderr2}")
        
        await ctx.send(embed=embed)
    
    else:
        await ctx.send(embed=create_error_embed("Invalid Action", "Use: list or limit"))


@bot.command(name="vps-proc")
@is_admin()
async def vps_proc_command(ctx, container_name: str):
    """
    Show running processes in VPS.
    Usage: ,vps-proc <container>
    """
    if not await container_exists(container_name):
        await ctx.send(embed=create_error_embed("VPS Not Found", f"Container `{container_name}` does not exist."))
        return
    
    code, stdout, stderr = await run_lxc_command([
        "exec", container_name, "--", "ps", "aux"
    ], timeout=10)
    
    if code == 0:
        output = truncate_text(stdout, 1800)
        embed = create_info_embed(
            f"Processes: {container_name}",
            f"```\n{output}\n```"
        )
    else:
        embed = create_error_embed("Command Failed", stderr)
    
    await ctx.send(embed=embed)


@bot.command(name="vps-logs")
@is_admin()
async def vps_logs_command(ctx, container_name: str, lines: int = 50):
    """
    Show VPS logs.
    Usage: ,vps-logs <container> [lines]
    """
    if not await container_exists(container_name):
        await ctx.send(embed=create_error_embed("VPS Not Found", f"Container `{container_name}` does not exist."))
        return
    
    lines = max(1, min(lines, 200))  # Limit between 1-200
    
    code, stdout, stderr = await run_lxc_command([
        "exec", container_name, "--",
        "journalctl", "-n", str(lines)
    ], timeout=15)
    
    if code == 0:
        output = truncate_text(stdout, 1800)
        embed = create_info_embed(
            f"Logs: {container_name} (Last {lines} lines)",
            f"```\n{output}\n```"
        )
    else:
        embed = create_error_embed("Command Failed", stderr)
    
    await ctx.send(embed=embed)


# ========================================
# MAIN ADMIN COMMANDS
# ========================================

@bot.command(name="admin-add")
@is_main_admin()
async def admin_add_command(ctx, user: discord.Member):
    """
    Add a user to admin list.
    Usage: ,admin-add @user
    """
    if add_admin(user.id):
        embed = create_success_embed(
            "Admin Added",
            f"{user.mention} is now an administrator."
        )
    else:
        embed = create_warning_embed(
            "Already Admin",
            f"{user.mention} is already an administrator."
        )
    
    await ctx.send(embed=embed)


@bot.command(name="admin-remove")
@is_main_admin()
async def admin_remove_command(ctx, user: discord.Member):
    """
    Remove a user from admin list.
    Usage: ,admin-remove @user
    """
    main_admin_id = int(os.getenv("MAIN_ADMIN_ID", "0"))
    
    if user.id == main_admin_id:
        await ctx.send(embed=create_error_embed("Cannot Remove", "Cannot remove the main administrator."))
        return
    
    if remove_admin(user.id):
        embed = create_success_embed(
            "Admin Removed",
            f"{user.mention} is no longer an administrator."
        )
    else:
        embed = create_warning_embed(
            "Not Admin",
            f"{user.mention} is not an administrator."
        )
    
    await ctx.send(embed=embed)


@bot.command(name="admin-list")
@is_main_admin()
async def admin_list_command(ctx):
    """
    List all administrators.
    Usage: ,admin-list
    """
    main_admin_id = int(os.getenv("MAIN_ADMIN_ID", "0"))
    admin_ids = get_all_admins()
    
    desc = f"**Main Administrator:**\n<@{main_admin_id}>\n\n"
    
    if admin_ids:
        desc += f"**Administrators ({len(admin_ids)}):**\n"
        for admin_id in admin_ids:
            desc += f"• <@{admin_id}>\n"
    else:
        desc += f"**Administrators:** None"
    
    embed = create_info_embed("👑 Administrator List", desc)
    
    await ctx.send(embed=embed)


# ========================================
# HELP COMMAND
# ========================================

@bot.command(name="help")
async def help_command(ctx):
    """Show help information."""
    main_admin_id = int(os.getenv("MAIN_ADMIN_ID", "0"))
    
    is_admin_user = is_user_admin(ctx.author.id, main_admin_id)
    is_main_admin_user = is_user_main_admin(ctx.author.id, main_admin_id)
    
    # User Commands Embed
    user_embed = create_info_embed(
        "📖 User Commands",
        "**Basic Commands:**\n"
        "`,ping` - Check bot latency\n"
        "`,uptime` - Show host and bot uptime\n"
        "`,myvps` / `,vps` - List your VPS\n"
        "`,panel` - Open VPS management panel\n"
        "`,panel @user` - View user's VPS (admin only)\n\n"
        
        "**VPS Sharing:**\n"
        "`,share @user [vps_number]` - Share your VPS\n"
        "`,unshare @user [vps_number]` - Revoke VPS access\n"
        "`,shared-panel @owner [vps_number]` - Access shared VPS\n"
    )
    
    embeds = [user_embed]
    
    # Admin Commands Embed
    if is_admin_user:
        admin_embed = create_info_embed(
            "🛠️ Admin Commands",
            "**VPS Management:**\n"
            "`,deploy <ram> <cpu> <disk> @user` - Deploy new VPS\n"
            "`,remove-vps @user [number] [reason]` - Remove VPS\n"
            "`,suspend-vps <container> [reason]` - Suspend VPS\n"
            "`,unsuspend-vps <container>` - Unsuspend VPS\n"
            "`,suspension-logs [container]` - View suspension history\n\n"
            
            "**Resources:**\n"
            "`,resize-vps <container> [ram] [cpu] [disk]` - Resize VPS\n"
            "`,add-resources <container> [ram+] [cpu+] [disk+]` - Add resources\n\n"
            
            "**Backup & Snapshots:**\n"
            "`,backup-vps <container>` - Create snapshot\n"
            "`,restore-vps <container> <snapshot>` - Restore snapshot\n"
            "`,snapshots <container>` - List snapshots\n\n"
            
            "**Information:**\n"
            "`,serverstats` / `,stats` - Server statistics\n"
            "`,userinfo @user` - User VPS info\n"
            "`,vpsinfo [container]` - VPS details\n\n"
            
            "**Advanced:**\n"
            "`,vps-net <container> list` - Show network info\n"
            "`,vps-net <container> limit <value>` - Set bandwidth limit\n"
            "`,vps-proc <container>` - Show processes\n"
            "`,vps-logs <container> [lines]` - Show logs\n"
            "`,cpu-monitor <status|enable|disable>` - CPU monitor control\n"
            "`,stop-all-vps` - Stop all VPS (with confirmation)\n"
        )
        embeds.append(admin_embed)
    
    # Main Admin Commands Embed
    if is_main_admin_user:
        main_admin_embed = create_info_embed(
            "👑 Main Admin Commands",
            "**Admin Management:**\n"
            "`,admin-add @user` - Add administrator\n"
            "`,admin-remove @user` - Remove administrator\n"
            "`,admin-list` - List all administrators\n"
        )
        embeds.append(main_admin_embed)
    
    # Send all embeds
    for embed in embeds:
        await ctx.send(embed=embed)


# ========================================
# ERROR HANDLER
# ========================================

@bot.event
async def on_command_error(ctx, error):
    """Global error handler for commands."""
    
    # Ignore command not found
    if isinstance(error, commands.CommandNotFound):
        return
    
    # Missing required argument
    if isinstance(error, commands.MissingRequiredArgument):
        embed = create_error_embed(
            "Missing Argument",
            f"Missing required argument: `{error.param.name}`\n\n"
            f"Use `,help` to see command usage."
        )
        await ctx.send(embed=embed)
        return
    
    # Bad argument
    if isinstance(error, commands.BadArgument):
        embed = create_error_embed(
            "Invalid Argument",
            f"Invalid argument provided.\n\n"
            f"Use `,help` to see command usage."
        )
        await ctx.send(embed=embed)
        return
    
    # Check failure (permission denied)
    if isinstance(error, commands.CheckFailure):
        embed = create_error_embed(
            "Access Denied",
            str(error)
        )
        await ctx.send(embed=embed)
        return
    
    # Discord not found error
    if isinstance(error, discord.NotFound):
        embed = create_error_embed(
            "Not Found",
            "The requested resource was not found."
        )
        await ctx.send(embed=embed)
        return
    
    # Log all other errors
    logger.error(f"Command error in {ctx.command}: {error}")
    logger.error(traceback.format_exc())
    
    # Send generic error message
    embed = create_error_embed(
        "System Error",
        "An unexpected error occurred. Please contact support.\n\n"
        f"Error: `{str(error)[:100]}`"
    )
    await ctx.send(embed=embed)


# ========================================
# CONFIGURATION SECTION
# ========================================

# Load configuration from environment variables with defaults
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "")
MAIN_ADMIN_ID = int(os.getenv("MAIN_ADMIN_ID", "0"))
VPS_USER_ROLE_ID = int(os.getenv("VPS_USER_ROLE_ID", "0")) if os.getenv("VPS_USER_ROLE_ID") else None

# Monitoring thresholds
CPU_THRESHOLD = float(os.getenv("CPU_THRESHOLD", "90.0"))
VPS_CPU_THRESHOLD = float(os.getenv("VPS_CPU_THRESHOLD", "95.0"))
VPS_RAM_THRESHOLD = float(os.getenv("VPS_RAM_THRESHOLD", "95.0"))

# Check intervals (seconds)
VPS_CHECK_INTERVAL = int(os.getenv("VPS_CHECK_INTERVAL", "600"))

# Storage pool
LXC_STORAGE_POOL = os.getenv("LXC_STORAGE_POOL", "default")


# ========================================
# MAIN ENTRY POINT
# ========================================

if __name__ == "__main__":
    # Validate configuration
    if not DISCORD_TOKEN:
        logger.error("DISCORD_TOKEN environment variable is not set!")
        logger.error("Please set DISCORD_TOKEN before running the bot.")
        sys.exit(1)
    
    if MAIN_ADMIN_ID == 0:
        logger.warning("MAIN_ADMIN_ID is not set! Admin commands will not work properly.")
        logger.warning("Please set MAIN_ADMIN_ID environment variable to your Discord user ID.")
    
    # Print startup info
    logger.info("=" * 60)
    logger.info(f"{BRAND_NAME} VPS Manager Bot")
    logger.info("=" * 60)
    logger.info(f"Main Admin ID: {MAIN_ADMIN_ID}")
    logger.info(f"CPU Threshold: {CPU_THRESHOLD}%")
    logger.info(f"VPS CPU Threshold: {VPS_CPU_THRESHOLD}%")
    logger.info(f"VPS RAM Threshold: {VPS_RAM_THRESHOLD}%")
    logger.info(f"VPS Check Interval: {VPS_CHECK_INTERVAL}s")
    logger.info(f"LXC Storage Pool: {LXC_STORAGE_POOL}")
    logger.info("=" * 60)
    
    # Run bot
    try:
        bot.run(DISCORD_TOKEN)
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        logger.error(traceback.format_exc())
        sys.exit(1)
