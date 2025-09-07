
ARG CUDA_IMAGE="12.1.1-devel-ubuntu22.04"
FROM nvidia/cuda:${CUDA_IMAGE}
RUN apt-get update && apt-get upgrade -y \
    && apt-get install -y git build-essential \
    python3 python3-pip gcc wget \
    ocl-icd-opencl-dev opencl-headers clinfo \
    libclblast-dev libopenblas-dev \
    && mkdir -p /etc/OpenCL/vendors && echo "libnvidia-opencl.so.1" > /etc/OpenCL/vendors/nvidia.icd
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

RUN apt-get install -y unzip && apt-get install -y curl 
RUN curl -fsSL https://kubevpn.dev/install.sh | sh
RUN ["bash", "-c", "which kubevpn"]

EXPOSE 8001
ENV PYTHONUNBUFFERED=1

CMD ["bash", "-c", "KUBECONFIG=/app/kube_config /usr/local/bin/kubevpn connect && uvicorn main:app --host 0.0.0.0 --port 8001"]