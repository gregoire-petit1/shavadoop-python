#!/usr/bin/env python3
"""Scan available TP machines from Telecom Paris status page.

Fetches machine status from https://tp.telecom-paris.fr/ajax.php
and identifies available machines for MapReduce deployment, preferring
truly free nodes (status Libre) and only falling back to remotely used
nodes when necessary.
"""

import argparse
import json
import logging
import sys
from typing import List, Dict, Any
from urllib.request import urlopen, Request
from urllib.error import URLError, HTTPError

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def fetch_machine_status(url: str = "https://tp.telecom-paris.fr/ajax.php") -> Dict[str, Any]:
    """Fetch machine status from TP ajax endpoint.
    
    Args:
        url: Status endpoint URL
        
    Returns:
        Dictionary with machine status
    """
    try:
        logger.info(f"Fetching machine status from {url}")
        
        # Add headers to mimic browser request
        req = Request(url, headers={
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)',
            'Accept': 'application/json, text/javascript, */*'
        })
        
        with urlopen(req, timeout=10) as response:
            data = response.read().decode('utf-8')

            # API returns JSON with key "data": [[host, up, local, remote, usage], ...]
            try:
                raw = json.loads(data)
                return parse_ajax_data(raw)
            except json.JSONDecodeError:
                logger.warning("Response is not JSON, parsing as text fallback")
                return parse_text_response(data)
            except Exception as e:  # pragma: no cover - defensive
                logger.error(f"Unexpected parsing error: {e}")
                return {}
                
    except HTTPError as e:
        logger.error(f"HTTP error: {e.code} - {e.reason}")
        return {}
    except URLError as e:
        logger.error(f"URL error: {e.reason}")
        return {}
    except Exception as e:
        logger.error(f"Unexpected error fetching status: {e}")
        return {}


def parse_ajax_data(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Parse JSON payload from the TP ajax endpoint.
    
    Expected shape: {"data": [[hostname, reachable(bool), local(int), remote(int), usage(int)], ...]}
    Status rules:
      - free   : reachable and local == 0 and remote == 0
      - remote : reachable and (local > 0 or remote > 0)
      - down   : otherwise
    """
    machines = {}

    rows = raw.get("data", [])
    for row in rows:
        if not isinstance(row, list) or len(row) < 2:
            continue
        host = row[0]
        reachable = bool(row[1])

        # Defensive parsing of numeric fields
        def to_int(value):
            try:
                return int(value)
            except Exception:
                return 0

        local = to_int(row[2]) if len(row) > 2 else 0
        remote = to_int(row[3]) if len(row) > 3 else 0
        usage = to_int(row[4]) if len(row) > 4 else 0

        status = "down"
        if reachable:
            if local == 0 and remote == 0 and usage == 0:
                status = "free"
            else:
                status = "remote"  # used from distance or locally

        machines[host] = {
            "status": status,
            "reachable": reachable,
            "local": local,
            "remote": remote,
            "usage": usage,
        }

    return {"machines": machines}


def parse_text_response(text: str) -> Dict[str, Any]:
    """Parse text/HTML response to extract machine info.
    
    Args:
        text: Response text
        
    Returns:
        Dictionary with parsed machine info
    """
    machines = {}
    
    # Common TP machine patterns: tp-1aXXX-YY, tp-salleXXX-YY
    # Status typically indicated by keywords: libre, occupé, disponible, etc.
    
    # Pattern for machine names
    machine_pattern = r'tp-[a-z0-9]+-\d+'
    
    # Find all machine names
    found_machines = re.findall(machine_pattern, text, re.IGNORECASE)
    
    for machine in found_machines:
        # Try to determine status from context
        # Look for status indicators near machine name
        machine_context = text[max(0, text.find(machine)-50):text.find(machine)+50]
        
        status = "unknown"
        if any(word in machine_context.lower() for word in ['libre', 'free', 'disponible', 'available']):
            status = "available"
        elif any(word in machine_context.lower() for word in ['occupé', 'busy', 'used']):
            status = "busy"
            
        machines[machine] = {"status": status}
    
    return {"machines": machines}


def extract_available_machines(status_data: Dict[str, Any],
                               room_filter: str = None,
                               allow_remote: bool = True) -> List[str]:
    """Extract and rank machines, preferring truly free nodes.
    
    Args:
        status_data: Parsed machine status dictionary
        room_filter: Optional room filter (e.g. "1a201")
        allow_remote: If True, include remotely used machines when free nodes are insufficient
        
    Returns:
        Ordered list of machine hostnames (free first, then remote if allowed)
    """
    if "machines" in status_data:
        machines_dict = status_data["machines"]
    elif isinstance(status_data, dict):
        machines_dict = status_data
    else:
        logger.warning("Unexpected status data format")
        return []

    free_nodes = []
    remote_nodes = []

    for machine_name, info in machines_dict.items():
        if room_filter and room_filter not in machine_name:
            continue

        if not isinstance(info, dict):
            continue

        status = info.get("status", "").lower()
        remote = info.get("remote", 0)
        local = info.get("local", 0)

        if status == "free":
            free_nodes.append(machine_name)
        elif status == "remote" and allow_remote:
            # Keep lightly used nodes before busy ones
            remote_nodes.append((remote + local, machine_name))

    # Sort: free alphabetical, then remote by load then name
    free_nodes.sort()
    remote_nodes.sort()

    ordered = free_nodes + [name for _, name in remote_nodes]
    return ordered


def generate_default_machines(count: int = 25, room: str = "1a201") -> List[str]:
    """Generate default machine list if scanning fails.
    
    Args:
        count: Number of machines to generate
        room: Room identifier
        
    Returns:
        List of machine hostnames
    """
    logger.warning(f"Generating default machine list ({count} machines)")
    
    machines = []
    for i in range(1, count + 1):
        machines.append(f"tp-{room}-{i:02d}.enst.fr")
    
    return machines


def save_machine_list(machines: List[str], output_file: str):
    """Save machine list to file.
    
    Args:
        machines: List of machine hostnames
        output_file: Output file path
    """
    try:
        with open(output_file, 'w') as f:
            for machine in machines:
                f.write(f"{machine}\n")
        
        logger.info(f"Saved {len(machines)} machines to {output_file}")
        
    except IOError as e:
        logger.error(f"Failed to write to {output_file}: {e}")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Scan available TP machines for MapReduce deployment"
    )
    parser.add_argument(
        '--url',
        default='https://tp.telecom-paris.fr/ajax.php',
        help='TP status endpoint URL'
    )
    parser.add_argument(
        '--room',
        help='Filter by room (e.g., 1a201, 2a101)'
    )
    parser.add_argument(
        '--min-machines',
        type=int,
        default=5,
        help='Minimum number of machines required (master + workers)'
    )
    parser.add_argument(
        '--output',
        default='available_machines.txt',
        help='Output file for machine list'
    )
    parser.add_argument(
        '--format',
        choices=['txt', 'json', 'yaml'],
        default='txt',
        help='Output format'
    )
    parser.add_argument(
        '--allow-remote',
        action='store_true',
        help='Allow remotely used machines when not enough free nodes'
    )
    parser.add_argument(
        '--fallback',
        action='store_true',
        help='Use fallback default machines if scan fails'
    )
    
    args = parser.parse_args()
    
    # Fetch machine status
    status_data = fetch_machine_status(args.url)
    
    if not status_data:
        if args.fallback:
            logger.warning("Scan failed, using fallback machines")
            machines = generate_default_machines(25, args.room or "1a201")
        else:
            logger.error("Failed to fetch machine status. Use --fallback for default list")
            return 1
    else:
        # Extract available machines
        machines = extract_available_machines(status_data, args.room, allow_remote=args.allow_remote)

        if len(machines) < args.min_machines:
            logger.warning(
                f"Only {len(machines)} acceptable machines found "
                f"(minimum: {args.min_machines})"
            )

            if args.allow_remote:
                logger.info("Including all remote/down candidates did not meet the minimum")

            if args.fallback:
                logger.info("Using fallback machines to meet minimum")
                fallback = generate_default_machines(args.min_machines, args.room or "1a201")
                machines.extend([m for m in fallback if m not in machines])
                machines = machines[:args.min_machines]
    
    if not machines:
        logger.error("No machines available")
        return 1
    
    # Print results
    logger.info(f"\n{'='*60}")
    logger.info(f"Found {len(machines)} available machines:")
    logger.info(f"{'='*60}")
    for i, machine in enumerate(machines, 1):
        logger.info(f"  {i:2d}. {machine}")
    logger.info(f"{'='*60}\n")
    
    # Save to file
    if args.format == 'txt':
        save_machine_list(machines, args.output)
    elif args.format == 'json':
        with open(args.output, 'w') as f:
            json.dump({"machines": machines}, f, indent=2)
        logger.info(f"Saved JSON to {args.output}")
    elif args.format == 'yaml':
        with open(args.output, 'w') as f:
            f.write("machines:\n")
            for machine in machines:
                f.write(f"  - {machine}\n")
        logger.info(f"Saved YAML to {args.output}")
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
