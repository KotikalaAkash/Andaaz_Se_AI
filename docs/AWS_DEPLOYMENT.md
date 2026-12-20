# AWS Deployment Guide (`ap-southeast-2`)

## 1. Minimum IAM Policy (ECS Task Role)
Attach this least-privilege policy to the ECS Task Role (do NOT use `AdministratorAccess` or static access keys):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["s3:GetObject", "s3:PutObject", "s3:ListBucket"],
      "Resource": [
        "arn:aws:s3:::<S3_BUCKET_NAME>",
        "arn:aws:s3:::<S3_BUCKET_NAME>/*"
      ]
    },
    {
      "Effect": "Allow",
      "Action": [
        "transcribe:StartTranscriptionJob",
        "transcribe:GetTranscriptionJob"
      ],
      "Resource": "*"
    }
  ]
}
```

## 2. Build & Push Backend to Amazon ECR (`ap-southeast-2`)
```powershell
aws ecr create-repository --repository-name andaaz-se-backend --region ap-southeast-2
aws ecr get-login-password --region ap-southeast-2 | docker login --username AWS --password-stdin <ACCOUNT_ID>.dkr.ecr.ap-southeast-2.amazonaws.com
docker build -t andaaz-se-backend ./backend
docker tag andaaz-se-backend:latest <ACCOUNT_ID>.dkr.ecr.ap-southeast-2.amazonaws.com/andaaz-se-backend:latest
docker push <ACCOUNT_ID>.dkr.ecr.ap-southeast-2.amazonaws.com/andaaz-se-backend:latest
```

## 3. ECS Fargate & ALB Timeout
- Deploy the ECR image on ECS Fargate (port `8000`, `GET /health` health check).
- **Important**: Increase the Application Load Balancer (ALB) **Idle Timeout** to **300 seconds** (default 60s will drop long multimodal requests).

## 4. Frontend on AWS Amplify Hosting
- Connect your GitHub repository to AWS Amplify Hosting, set app root to `frontend`, and set `VITE_API_BASE_URL=https://<your-ecs-alb-domain>`.
