aws_region        = "us-east-1"
project_name      = "mlops-platform"
environment       = "production"
vpc_cidr          = "10.0.0.0/16"
availability_zones = ["us-east-1a", "us-east-1b", "us-east-1c"]

eks_cluster_version = "1.29"

cpu_instance_types = ["m5.xlarge", "m5.2xlarge"]
cpu_desired_size   = 3
cpu_max_size       = 10
cpu_min_size       = 2

gpu_training_instance_types  = ["g5.12xlarge"]
gpu_training_desired_size    = 0
gpu_training_max_size        = 8
gpu_inference_instance_types = ["g5.xlarge"]
gpu_inference_desired_size   = 2
gpu_inference_max_size       = 20
