# Gemini Enterprise Group Licensing

A Python CLI tool to synchronize Gemini Enterprise (formerly Google Cloud Agentspace) user licenses with Google Workspace Group membership.

## Features

- **Sync licenses with Google Groups**: Automatically add/remove Gemini Enterprise licenses based on group membership
- **Multiple group support**: Read from multiple Google Groups and deduplicate members
- **Dry run mode**: Preview changes before applying them
- **Detailed reporting**: See which users were added/removed and their group memberships

## Prerequisites

1. **Google Cloud Setup**
   - Enable the [Admin SDK API](https://console.cloud.google.com/apis/library/admin.googleapis.com)
   - Enable the [Discovery Engine API](https://console.cloud.google.com/apis/library/discoveryengine.googleapis.com)
   - Active Gemini Enterprise subscription

2. **Authentication**
   ```bash
   gcloud auth application-default login \
     --scopes="https://www.googleapis.com/auth/admin.directory.group.member.readonly,https://www.googleapis.com/auth/cloud-platform"
   ```

3. **Permissions**
   - Google Workspace admin privileges (to read group members)
   - Discovery Engine Admin role (to manage licenses)

## Installation

```bash
git clone https://github.com/mlaslie/gemini-enterprise-group-licensing.git
cd gemini-enterprise-group-licensing
pip install -r requirements.txt
```

## Configuration

### Option 1: Environment Variables

```bash
export GEMINI_PROJECT_ID=your-project-id
export GEMINI_PROJECT_NUMBER=your-project-number
export GEMINI_SUBSCRIPTION_ID=your-subscription-id
```

### Option 2: .env File

Rename the example file and edit with your values:

```bash
mv dot_env_file .env
```

Then edit `.env` with your values:

```
GEMINI_PROJECT_ID=your-project-id
GEMINI_PROJECT_NUMBER=your-project-number
GEMINI_SUBSCRIPTION_ID=your-subscription-id
```

### Google Groups File

Create a file with one Google Group email per line:

```
# google_groups.txt
group1@yourdomain.com
group2@yourdomain.com
```

### Finding Your Configuration Values

| Value | How to Find |
|-------|-------------|
| `PROJECT_ID` | Google Cloud Console → Project selector |
| `PROJECT_NUMBER` | `gcloud projects describe YOUR_PROJECT_ID --format="value(projectNumber)"` |
| `SUBSCRIPTION_ID` | Google Cloud Console → Gemini Enterprise → Settings → License |

## Usage

### Basic Usage

```bash
python sync_licenses.py --groups google_groups.txt --env .env
```

### Dry Run (Preview Changes)

```bash
python sync_licenses.py --groups google_groups.txt --env .env --dry-run
```

### Using Environment Variables

```bash
export GEMINI_PROJECT_ID=my-project
export GEMINI_PROJECT_NUMBER=123456789
export GEMINI_SUBSCRIPTION_ID=my-subscription
python sync_licenses.py --groups google_groups.txt
```

### Verbose Output

```bash
python sync_licenses.py --groups google_groups.txt --env .env --verbose
```

## Command Line Options

| Option | Short | Description |
|--------|-------|-------------|
| `--groups FILE` | `-g` | Path to file containing Google Group emails (required) |
| `--env FILE` | `-e` | Path to .env file (optional) |
| `--dry-run` | `-n` | Preview changes without applying them |
| `--verbose` | `-v` | Enable verbose logging |
| `--help` | `-h` | Show help message |

## Example Output

```
============================================================
GEMINI ENTERPRISE LICENSE SYNC REPORT
============================================================
Project: my-project
Subscription: my-subscription
------------------------------------------------------------
Google Groups (2):
  - engineering@company.com
  - product@company.com
============================================================

LICENSES ADDED: 2
----------------------------------------
  + newuser1@company.com
      Groups: engineering@company.com
  + newuser2@company.com
      Groups: engineering@company.com, product@company.com

LICENSES REMOVED: 1
----------------------------------------
  - olduser@company.com

============================================================
TOTAL LICENSED USERS: 15
============================================================
```

## How It Works

1. Reads all Google Groups from the specified file
2. Fetches members from each group via the Admin SDK Directory API
3. Deduplicates members across all groups
4. Fetches currently licensed users via the Discovery Engine API
5. Calculates the difference (users to add/remove)
6. Applies changes (unless `--dry-run` is specified)
7. Outputs a summary report