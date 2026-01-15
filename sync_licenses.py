"""
Gemini Enterprise License Sync with Google Groups

This script synchronizes Gemini Enterprise licenses with Google Group membership:
1. Reads Google Group names from a file (one per line)
2. Lists email addresses in each Google Group
3. Lists email addresses with assigned Gemini Enterprise licenses
4. Adds licenses to new group members, removes licenses from non-members
5. Outputs a report of changes made

Prerequisites:
1. Enable Admin SDK API and Discovery Engine API in Google Cloud Console
2. Authenticate: gcloud auth application-default login --scopes="https://www.googleapis.com/auth/admin.directory.group.member.readonly,https://www.googleapis.com/auth/cloud-platform"
3. Your user account must have admin privileges
4. Set environment variables or create .env file:
   - GEMINI_PROJECT_ID
   - GEMINI_PROJECT_NUMBER
   - GEMINI_SUBSCRIPTION_ID
5. Create google_groups.txt with one group email per line
"""

import argparse
import logging
import os
import subprocess
import sys
import requests
import google.auth
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from pathlib import Path

try:
    from dotenv import load_dotenv
    DOTENV_AVAILABLE = True
except ImportError:
    DOTENV_AVAILABLE = False

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# =============================================================================
# Configuration Functions
# =============================================================================

def load_config(env_file: str | None = None) -> dict[str, str]:
    """
    Load configuration from environment variables.
    Optionally loads from .env file first if python-dotenv is available.
    
    Args:
        env_file: Optional path to .env file
        
    Returns:
        Dictionary of configuration values
    """
    # Load .env file if specified and dotenv is available
    if env_file and DOTENV_AVAILABLE:
        if Path(env_file).exists():
            load_dotenv(env_file)
            logger.info(f"Loaded environment from {env_file}")
        else:
            logger.warning(f"Env file not found: {env_file}")
    elif env_file and not DOTENV_AVAILABLE:
        logger.warning("python-dotenv not installed. Install with: pip install python-dotenv")
    
    # Read from environment variables (standard practice)
    config = {
        'PROJECT_ID': os.getenv('GEMINI_PROJECT_ID'),
        'PROJECT_NUMBER': os.getenv('GEMINI_PROJECT_NUMBER'),
        'SUBSCRIPTION_ID': os.getenv('GEMINI_SUBSCRIPTION_ID'),
    }
    
    return config


def validate_config(config: dict[str, str]) -> bool:
    """Validate that all required configuration values are present."""
    required = ['PROJECT_ID', 'PROJECT_NUMBER', 'SUBSCRIPTION_ID']
    missing = [key for key in required if not config.get(key)]
    
    if missing:
        logger.error(f"Missing required environment variables: {', '.join(f'GEMINI_{k}' for k in missing)}")
        return False
    
    return True


def load_google_groups(filepath: str) -> list[str]:
    """
    Load Google Group emails from file.
    Supports comments (#) and blank lines.
    
    Args:
        filepath: Path to the groups file
        
    Returns:
        List of group email addresses
    """
    groups = []
    
    try:
        with open(filepath, 'r') as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                # Skip empty lines and comments
                if not line or line.startswith('#'):
                    continue
                # Basic email validation
                if '@' not in line:
                    logger.warning(f"Line {line_num}: Invalid email format, skipping: {line}")
                    continue
                groups.append(line)
        
        logger.info(f"Loaded {len(groups)} groups from {filepath}")
        return groups
        
    except FileNotFoundError:
        logger.error(f"Groups file not found: {filepath}")
        return []
    except Exception as e:
        logger.error(f"Error reading groups file: {e}")
        return []


# =============================================================================
# Google Group Functions
# =============================================================================

def get_directory_service():
    """Create an authenticated Directory API service using Application Default Credentials."""
    credentials, project = google.auth.default(
        scopes=['https://www.googleapis.com/auth/admin.directory.group.member.readonly']
    )
    service = build('admin', 'directory_v1', credentials=credentials)
    return service


def get_group_members(group_email: str) -> set[str] | None:
    """
    Get all member email addresses from a Google Group.
    
    Args:
        group_email: The email address of the group
        
    Returns:
        Set of member email addresses (lowercase), or None on failure
    """
    logger.info(f"Fetching members for group: {group_email}")
    
    try:
        service = get_directory_service()
        
        all_members = set()
        page_token = None
        
        while True:
            results = service.members().list(
                groupKey=group_email,
                pageToken=page_token,
                maxResults=200
            ).execute()
            
            for member in results.get('members', []):
                email = member.get('email', '').lower()
                if email:
                    all_members.add(email)
            
            page_token = results.get('nextPageToken')
            if not page_token:
                break
        
        logger.info(f"Found {len(all_members)} members in group")
        return all_members
        
    except google.auth.exceptions.DefaultCredentialsError as e:
        logger.error(f"Credentials error: {e}")
        return None
    except HttpError as e:
        logger.error(f"API error: {e.resp.status} - {e.reason}")
        return None
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        return None


# =============================================================================
# Gemini Enterprise License Functions
# =============================================================================

def get_access_token() -> str:
    """Get access token using gcloud CLI."""
    result = subprocess.run(
        ["gcloud", "auth", "print-access-token"],
        capture_output=True,
        text=True,
        check=True
    )
    return result.stdout.strip()


def get_licensed_users(project_id: str) -> set[str] | None:
    """
    Get all users with assigned Gemini Enterprise licenses.
    
    Args:
        project_id: The Google Cloud project ID
        
    Returns:
        Set of licensed user email addresses (lowercase), or None on failure
    """
    logger.info(f"Fetching licensed users for project: {project_id}")
    
    url = (
        f"https://global-discoveryengine.googleapis.com/v1/projects/{project_id}"
        f"/locations/global/userStores/default_user_store/userLicenses"
    )
    
    try:
        token = get_access_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-Goog-User-Project": project_id
        }
        
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        
        result = response.json()
        licensed_users = set()
        
        for license_info in result.get('userLicenses', []):
            email = license_info.get('userPrincipal', '').lower()
            if email:
                licensed_users.add(email)
        
        logger.info(f"Found {len(licensed_users)} licensed users")
        return licensed_users
        
    except subprocess.CalledProcessError as e:
        logger.error(f"Failed to get access token: {e}")
        return None
    except requests.exceptions.RequestException as e:
        logger.error(f"API request failed: {e}")
        if hasattr(e, 'response') and e.response is not None:
            logger.error(f"Response body: {e.response.text}")
        return None
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        return None


def assign_licenses(project_id: str, project_number: str, subscription_id: str, emails: list[str]) -> bool:
    """
    Assign Gemini Enterprise licenses to a list of users.
    
    Args:
        project_id: The Google Cloud project ID
        project_number: The Google Cloud project number
        subscription_id: The license subscription ID
        emails: List of email addresses to assign licenses to
        
    Returns:
        True if successful, False otherwise
    """
    if not emails:
        return True
    
    logger.info(f"Assigning licenses to {len(emails)} users")
    
    url = (
        f"https://global-discoveryengine.googleapis.com/v1/projects/{project_id}"
        f"/locations/global/userStores/default_user_store:batchUpdateUserLicenses"
    )
    
    user_licenses = [
        {
            "userPrincipal": email,
            "licenseConfig": f"projects/{project_number}/locations/global/licenseConfigs/{subscription_id}"
        }
        for email in emails
    ]
    
    payload = {
        "inlineSource": {
            "userLicenses": user_licenses,
            "updateMask": {
                "paths": ["userPrincipal", "licenseConfig"]
            }
        },
        "deleteUnassignedUserLicenses": False
    }
    
    try:
        token = get_access_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-Goog-User-Project": project_id
        }
        
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()
        
        logger.info(f"Successfully assigned {len(emails)} licenses")
        return True
        
    except Exception as e:
        logger.error(f"Failed to assign licenses: {e}")
        return False


def remove_licenses(project_id: str, emails: list[str]) -> bool:
    """
    Remove Gemini Enterprise licenses from a list of users.
    
    Args:
        project_id: The Google Cloud project ID
        emails: List of email addresses to remove licenses from
        
    Returns:
        True if successful, False otherwise
    """
    if not emails:
        return True
    
    logger.info(f"Removing licenses from {len(emails)} users")
    
    url = (
        f"https://global-discoveryengine.googleapis.com/v1/projects/{project_id}"
        f"/locations/global/userStores/default_user_store:batchUpdateUserLicenses"
    )
    
    user_licenses = [{"userPrincipal": email} for email in emails]
    
    payload = {
        "inlineSource": {
            "userLicenses": user_licenses,
            "updateMask": {
                "paths": ["userPrincipal", "licenseConfig"]
            }
        },
        "deleteUnassignedUserLicenses": True
    }
    
    try:
        token = get_access_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-Goog-User-Project": project_id
        }
        
        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()
        
        logger.info(f"Successfully removed {len(emails)} licenses")
        return True
        
    except Exception as e:
        logger.error(f"Failed to remove licenses: {e}")
        return False


# =============================================================================
# Sync and Report Functions
# =============================================================================

def get_all_group_members(google_groups: list[str]) -> tuple[set[str], dict[str, list[str]]] | None:
    """
    Get all members from all Google Groups with group membership tracking.
    
    Args:
        google_groups: List of Google Group email addresses
        
    Returns:
        Tuple of (unique_members_set, user_to_groups_mapping) or None on failure
    """
    all_members = set()
    user_groups_map = {}  # Maps user email to list of groups they belong to
    
    for group_email in google_groups:
        group_members = get_group_members(group_email)
        if group_members is None:
            logger.warning(f"Failed to get members for group: {group_email}")
            continue
        
        for member in group_members:
            all_members.add(member)
            if member not in user_groups_map:
                user_groups_map[member] = []
            user_groups_map[member].append(group_email)
    
    if not all_members:
        return None
    
    return all_members, user_groups_map


def sync_licenses(config: dict[str, str], google_groups: list[str], dry_run: bool = False):
    """
    Sync Gemini Enterprise licenses with Google Group membership.
    
    Args:
        config: Configuration dictionary with PROJECT_ID, PROJECT_NUMBER, SUBSCRIPTION_ID
        google_groups: List of Google Group email addresses
        dry_run: If True, don't make changes, just report what would happen
    
    Returns:
        Tuple of (users_added_with_groups, users_removed, total_licensed) or None on failure
    """
    project_id = config.get('PROJECT_ID')
    project_number = config.get('PROJECT_NUMBER')
    subscription_id = config.get('SUBSCRIPTION_ID')
    
    # Step 1: Get all members from all Google Groups with group tracking
    result = get_all_group_members(google_groups)
    if result is None:
        logger.error("No group members found across all groups")
        return None
    
    all_group_members, user_groups_map = result
    logger.info(f"Total unique members across all groups: {len(all_group_members)}")
    
    # Step 2: Get currently licensed users
    licensed_users = get_licensed_users(project_id)
    if licensed_users is None:
        logger.error("Failed to get licensed users")
        return None
    
    # Step 3: Calculate differences
    users_to_add = all_group_members - licensed_users
    users_to_remove = licensed_users - all_group_members
    
    # Build users_added with their group memberships
    users_added_with_groups = {
        user: user_groups_map.get(user, [])
        for user in users_to_add
    }
    
    # Step 4: Apply changes (unless dry run)
    if dry_run:
        logger.info("DRY RUN: No changes will be made")
    else:
        add_success = assign_licenses(project_id, project_number, subscription_id, list(users_to_add))
        remove_success = remove_licenses(project_id, list(users_to_remove))
        
        if not add_success or not remove_success:
            logger.warning("Some license operations failed")
    
    # Calculate final total
    total_licensed = len(all_group_members)
    
    return users_added_with_groups, list(users_to_remove), total_licensed


def print_report(config: dict[str, str], google_groups: list[str], users_added_with_groups: dict[str, list[str]], users_removed: list[str], total_licensed: int, dry_run: bool = False):
    """Print a summary report of the sync operation."""
    
    print("\n" + "=" * 60)
    if dry_run:
        print("GEMINI ENTERPRISE LICENSE SYNC REPORT (DRY RUN)")
    else:
        print("GEMINI ENTERPRISE LICENSE SYNC REPORT")
    print("=" * 60)
    print(f"Project: {config.get('PROJECT_ID')}")
    print(f"Subscription: {config.get('SUBSCRIPTION_ID')}")
    print("-" * 60)
    print(f"Google Groups ({len(google_groups)}):")
    for group in google_groups:
        print(f"  - {group}")
    print("=" * 60)
    
    action_word = "TO ADD" if dry_run else "ADDED"
    print(f"\nLICENSES {action_word}: {len(users_added_with_groups)}")
    print("-" * 40)
    if users_added_with_groups:
        for email in sorted(users_added_with_groups.keys()):
            groups = users_added_with_groups[email]
            groups_str = ", ".join(groups)
            print(f"  + {email}")
            print(f"      Groups: {groups_str}")
    else:
        print("  (none)")
    
    action_word = "TO REMOVE" if dry_run else "REMOVED"
    print(f"\nLICENSES {action_word}: {len(users_removed)}")
    print("-" * 40)
    if users_removed:
        for email in sorted(users_removed):
            print(f"  - {email}")
    else:
        print("  (none)")
    
    print("\n" + "=" * 60)
    print(f"TOTAL LICENSED USERS: {total_licensed}")
    print("=" * 60 + "\n")


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description='Sync Gemini Enterprise licenses with Google Group membership',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Environment Variables:
  GEMINI_PROJECT_ID       Google Cloud Project ID
  GEMINI_PROJECT_NUMBER   Google Cloud Project Number
  GEMINI_SUBSCRIPTION_ID  Gemini Enterprise Subscription ID

Examples:
  # Basic usage with .env file
  %(prog)s --groups google_groups.txt --env .env

  # Using environment variables directly
  export GEMINI_PROJECT_ID=my-project
  export GEMINI_PROJECT_NUMBER=123456789
  export GEMINI_SUBSCRIPTION_ID=my-subscription
  %(prog)s --groups google_groups.txt

  # Dry run to see what would change
  %(prog)s --groups google_groups.txt --env .env --dry-run
        """
    )
    
    parser.add_argument(
        '-g', '--groups',
        required=True,
        help='Path to file containing Google Group emails (one per line)'
    )
    
    parser.add_argument(
        '-e', '--env',
        help='Path to .env file (optional, can use environment variables instead)'
    )
    
    parser.add_argument(
        '-n', '--dry-run',
        action='store_true',
        help='Show what would be changed without making actual changes'
    )
    
    parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='Enable verbose logging'
    )
    
    return parser.parse_args()


def main():
    """Main function to run the license sync."""
    
    args = parse_args()
    
    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    print("\nStarting Gemini Enterprise License Sync...")
    
    # Load configuration
    config = load_config(args.env)
    if not validate_config(config):
        print("\nConfiguration error. Set required environment variables or use --env flag.")
        print("Required: GEMINI_PROJECT_ID, GEMINI_PROJECT_NUMBER, GEMINI_SUBSCRIPTION_ID")
        sys.exit(1)
    
    # Load Google Groups
    google_groups = load_google_groups(args.groups)
    if not google_groups:
        print(f"\nNo valid groups found in {args.groups}")
        sys.exit(1)
    
    print(f"Loaded {len(google_groups)} groups to sync")
    
    if args.dry_run:
        print("DRY RUN MODE: No changes will be made")
    
    # Run sync
    result = sync_licenses(config, google_groups, dry_run=args.dry_run)
    
    if result is None:
        print("\nSync failed. Check logs for details.")
        sys.exit(1)
    
    users_added_with_groups, users_removed, total_licensed = result
    print_report(config, google_groups, users_added_with_groups, users_removed, total_licensed, dry_run=args.dry_run)


if __name__ == "__main__":
    main()