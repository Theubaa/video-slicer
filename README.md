# Video Splitter Web Application

A FastAPI web application that allows users to upload large video files (up to 5GB) and split them into 60-second chunks named `chun1`, `chun2`, etc., with automatic ZIP file generation.

## Features

- **Large File Support**: Handle videos up to 5GB
- **Fast Processing**: Uses FFmpeg stream copy for efficient splitting
- **Customizable Chunks**: Configurable chunk duration (default: 60 seconds)
- **Automatic Naming**: Chunks are automatically named chun1, chun2, chun3, etc.
- **ZIP Download**: Automatic ZIP file generation for easy download
- **Web Interface**: Clean, responsive web UI for easy file upload

## EC2 Setup Instructions

### 1. Launch EC2 Instance

```bash
# Launch an EC2 instance with Ubuntu 22.04 LTS
# Recommended instance type: t3.medium or larger for video processing
# Storage: At least 20GB for temporary video processing
# Security Group: Allow HTTP (80), HTTPS (443), and SSH (22)
```

### 2. Connect to EC2 Instance

```bash
# SSH into your EC2 instance
ssh -i your-key.pem ubuntu@your-ec2-public-ip
```

### 3. Update System and Install Dependencies

```bash
# Update package list
sudo apt update && sudo apt upgrade -y

# Install Python, pip, and other dependencies
sudo apt install -y python3 python3-pip python3-venv python3-dev
sudo apt install -y build-essential libssl-dev libffi-dev

# Install FFmpeg (required for video processing)
sudo apt install -y ffmpeg

# Verify FFmpeg installation
ffmpeg -version
ffprobe -version
```

### 4. Clone/Upload Project Files

```bash
# Option A: Clone from Git (if you have a repository)
git clone <your-repo-url>
cd video-splitter

# Option B: Upload files manually using SCP
# From your local machine:
scp -i your-key.pem -r ./video_splitter_zip.py ./web_app.py ./requirements.txt ./templates ./static ubuntu@your-ec2-public-ip:~/
```

### 5. Set Up Python Environment

```bash
# Create virtual environment
python3 -m venv venv

# Activate virtual environment
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip

# Install Python dependencies
pip install -r requirements.txt
```

### 6. Configure Firewall and Security

```bash
# Allow HTTP traffic through UFW
sudo ufw allow 80
sudo ufw allow 443
sudo ufw allow 22
sudo ufw enable

# Check UFW status
sudo ufw status
```

### 7. Run the Application

#### Option A: Direct Run (for testing)
```bash
# Activate virtual environment
source venv/bin/activate

# Run the application
uvicorn web_app:app --host 0.0.0.0 --port 80
```

#### Option B: Production Run with Systemd (Recommended)

```bash
# Create systemd service file
sudo nano /etc/systemd/system/video-splitter.service
```

Add the following content:
```ini
[Unit]
Description=Video Splitter Web Application
After=network.target

[Service]
Type=exec
User=ubuntu
WorkingDirectory=/home/ubuntu
Environment=PATH=/home/ubuntu/venv/bin
ExecStart=/home/ubuntu/venv/bin/uvicorn web_app:app --host 0.0.0.0 --port 80
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
# Enable and start the service
sudo systemctl daemon-reload
sudo systemctl enable video-splitter
sudo systemctl start video-splitter

# Check service status
sudo systemctl status video-splitter

# View logs
sudo journalctl -u video-splitter -f
```

### 8. Set Up Nginx (Optional but Recommended)

```bash
# Install Nginx
sudo apt install -y nginx

# Create Nginx configuration
sudo nano /etc/nginx/sites-available/video-splitter
```

Add the following content:
```nginx
server {
    listen 80;
    server_name your-domain.com;  # Replace with your domain or EC2 public IP

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # Increase timeout for large file uploads
        proxy_connect_timeout 300s;
        proxy_send_timeout 300s;
        proxy_read_timeout 300s;
    }

    # Increase client max body size for large video uploads
    client_max_body_size 5G;
}
```

```bash
# Enable the site
sudo ln -s /etc/nginx/sites-available/video-splitter /etc/nginx/sites-enabled/
sudo rm /etc/nginx/sites-enabled/default

# Test Nginx configuration
sudo nginx -t

# Restart Nginx
sudo systemctl restart nginx

# Update the web app to run on port 8000 instead of 80
# Edit the systemd service file:
sudo nano /etc/systemd/system/video-splitter.service
# Change port from 80 to 8000 in ExecStart
# Reload and restart:
sudo systemctl daemon-reload
sudo systemctl restart video-splitter
```

### 9. Access the Application

- **Direct Access**: `http://your-ec2-public-ip`
- **With Nginx**: `http://your-ec2-public-ip` (same URL, but proxied through Nginx)

### 10. Monitor and Maintain

```bash
# Check application logs
sudo journalctl -u video-splitter -f

# Check Nginx logs
sudo tail -f /var/log/nginx/access.log
sudo tail -f /var/log/nginx/error.log

# Monitor disk space (important for video processing)
df -h

# Check running processes
ps aux | grep uvicorn
ps aux | grep nginx

# Restart services if needed
sudo systemctl restart video-splitter
sudo systemctl restart nginx
```

## Local Development Setup

For local development on Windows:

```powershell
# Install FFmpeg
choco install ffmpeg -y

# Create virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Run locally
uvicorn web_app:app --host 127.0.0.1 --port 8000
```

## File Structure

```
video-splitter/
├── web_app.py              # FastAPI web application
├── video_splitter_zip.py   # Core video processing logic
├── requirements.txt        # Python dependencies
├── templates/             # HTML templates
│   ├── index.html        # Upload page
│   ├── result.html       # Results page
│   └── error.html        # Error page
├── static/               # Static assets
│   └── styles.css       # CSS styling
└── data/                # Generated during runtime
    ├── uploads/         # Temporary upload storage
    └── jobs/            # Processing job directories
```

## Configuration

- **Chunk Duration**: Default 60 seconds, configurable via web interface
- **File Size Limit**: Up to 5GB (configurable in Nginx)
- **Output Format**: Same as input format (preserves original codec)
- **Processing**: Fast stream copy (no re-encoding)

## Troubleshooting

### Common Issues

1. **FFmpeg not found**
   ```bash
   sudo apt install -y ffmpeg
   ```

2. **Permission denied errors**
   ```bash
   sudo chown -R ubuntu:ubuntu /home/ubuntu/
   ```

3. **Port already in use**
   ```bash
   sudo netstat -tlnp | grep :80
   sudo kill -9 <PID>
   ```

4. **Large file upload fails**
   - Check Nginx `client_max_body_size` setting
   - Verify UFW firewall allows HTTP traffic

5. **Disk space issues**
   ```bash
   df -h
   sudo rm -rf /home/ubuntu/data/jobs/*  # Clean old job data
   ```

### Performance Tuning

- **Instance Type**: Use t3.medium or larger for better performance
- **Storage**: Use EBS gp3 for better I/O performance
- **Memory**: Ensure sufficient RAM for video processing

## Security Considerations

- Use HTTPS in production (Let's Encrypt with Certbot)
- Restrict access to EC2 security groups
- Regular security updates: `sudo apt update && sudo apt upgrade`
- Monitor logs for suspicious activity
- Consider using AWS WAF for additional protection

## Cost Optimization

- Use Spot Instances for non-critical workloads
- Monitor CloudWatch metrics
- Set up billing alerts
- Use S3 for long-term storage of processed videos

## Support

For issues or questions:
1. Check the logs: `sudo journalctl -u video-splitter -f`
2. Verify FFmpeg installation: `ffmpeg -version`
3. Check service status: `sudo systemctl status video-splitter`
4. Monitor disk space: `df -h`
