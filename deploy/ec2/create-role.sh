#!/usr/bin/env bash
# Create the EC2 instance role for Sheldon with everything it needs.
# Run from your laptop (AWS CLI logged in to the target account), repo root:
#
#   bash deploy/ec2/create-role.sh            # role name: anparida-kcs-mcp
#   ROLE_NAME=my-role bash deploy/ec2/create-role.sh
#
# Creates:
#   - IAM role + instance profile (same name), trusted by EC2
#   - AmazonSSMManagedInstanceCore   -> connect with Session Manager (no SSH keys / port 22)
#   - inline policy "bedrock-claude" -> call Claude on Bedrock (+ one-time model subscription)
set -euo pipefail

ROLE="${ROLE_NAME:-anparida-kcs-mcp}"
HERE="$(cd "$(dirname "$0")" && pwd)"

if aws iam get-role --role-name "$ROLE" >/dev/null 2>&1; then
  echo "Role $ROLE exists - updating its policies."
else
  aws iam create-role --role-name "$ROLE" \
    --assume-role-policy-document "file://$HERE/trust-policy.json" \
    --description "Sheldon (Qualys CS AI assistant) on EC2" >/dev/null
  echo "Created role $ROLE"
fi

aws iam attach-role-policy --role-name "$ROLE" \
  --policy-arn arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore
aws iam put-role-policy --role-name "$ROLE" --policy-name bedrock-claude \
  --policy-document "file://$HERE/instance-role-policy.json"
echo "Attached AmazonSSMManagedInstanceCore + inline policy bedrock-claude"

if ! aws iam get-instance-profile --instance-profile-name "$ROLE" >/dev/null 2>&1; then
  aws iam create-instance-profile --instance-profile-name "$ROLE" >/dev/null
  aws iam add-role-to-instance-profile --instance-profile-name "$ROLE" --role-name "$ROLE"
  echo "Created instance profile $ROLE"
fi

echo "Done. Pick '$ROLE' as the IAM instance profile when you launch the EC2 instance."
