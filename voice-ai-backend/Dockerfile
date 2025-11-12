# --- STAGE 1: Use the correct, modern, arm64 base image ---
# This image is based on Amazon Linux 2023 and has modern Python/compilers
FROM public.ecr.aws/lambda/python:3.12-arm64

WORKDIR /var/task

# --- STAGE 2: Install requirements ---
# This is now *tiny* and *fast*. We no longer need 'build-essential'
# because we are not compiling torch or numpy.
COPY requirements.txt .
RUN pip install -r requirements.txt

# --- STAGE 3: Copy our application code ---
COPY app/ ./app
# We no longer need to copy salon_kb.md, our /lifespan
# function will call a "seed_qdrant" script instead.

# --- STAGE 4: Set the command ---
CMD ["app.main.handler"]