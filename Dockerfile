FROM nvidia/cuda:12.4.1-runtime-ubuntu22.04
ENV DEBIAN_FRONTEND=noninteractive NVIDIA_DRIVER_CAPABILITIES=compute,utility,graphics
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-pip ca-certificates curl xz-utils libgl1 libx11-6 libxi6 libxrender1 libxxf86vm1 libxfixes3 libsm6 libice6 libgomp1 && rm -rf /var/lib/apt/lists/*
RUN curl -fL https://download.blender.org/release/Blender4.5/blender-4.5.3-linux-x64.tar.xz -o /tmp/blender.tar.xz && mkdir /opt/blender && tar -xJf /tmp/blender.tar.xz -C /opt/blender --strip-components=1 && rm /tmp/blender.tar.xz
ENV PATH=/opt/blender:$PATH
WORKDIR /app
COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt
COPY handler.py render.py ./
CMD ["python3", "-u", "handler.py"]
