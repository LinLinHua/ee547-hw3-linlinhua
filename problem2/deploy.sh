#!/bin/bash
# (P-Req E) Deploys the api_server.py to an EC2 instance.

# (P-Req E) Check for required arguments: key file and IP
if [ $# -ne 2 ]; then
    echo "Usage: $0 <key_file.pem> <ec2_public_ip>"
    echo "Example: ./deploy.sh ~/my-key.pem 54.1.2.3"
    exit 1
fi

KEY_FILE="$1"
EC2_IP="$2"
# (P-Req E) Assumes Amazon Linux 2023 (user 'ec2-user')
# If using Ubuntu, change to 'ubuntu'
EC2_USER="ec2-user"
REMOTE_HOST="${EC2_USER}@${EC2_IP}"

echo "Deploying to EC2 instance: $EC2_IP"

# 1. (P-Req E) Copy files using scp
echo "Copying api_server.py and requirements.txt..."
scp -i "$KEY_FILE" -o StrictHostKeyChecking=no api_server.py "$REMOTE_HOST":~
scp -i "$KEY_FILE" -o StrictHostKeyChecking=no requirements.txt "$REMOTE_HOST":~

if [ $? -ne 0 ]; then
    echo "SCP failed. Check your key file path, IP, and permissions."
    exit 1
fi

# 2. (P-Req E) Connect via SSH and run install/start commands
echo "Connecting via SSH to install dependencies and start server..."
ssh -i "$KEY_FILE" -o StrictHostKeyChecking=no "$REMOTE_HOST" << 'EOF'
    # (P-Req E) Install dependencies
    # This assumes Amazon Linux 2023
    echo "Installing dependencies (boto3)..."
    sudo yum install python3 python3-pip -y > /dev/null
    pip3 install -r requirements.txt --quiet --user

    # (P-Req E) Kill any existing server to prevent "port in use"
    echo "Killing any existing server..."
    pkill -f api_server.py

    # (P-Req E) Start server in background using nohup
    echo "Starting server on port 8080..."
    nohup python3 api_server.py 8080 > server.log 2>&1 &

    echo "Server started. Check server.log for status."
EOF

echo "-------------------"
echo "Deployment complete."
echo "-------------------"
# (P-Req E) Print test command
echo "Test your server (wait ~10s for it to start):"
echo "curl http://$EC2_IP:8080/papers/recent?category=cs.LG"

