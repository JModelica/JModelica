# JModelica — multi-architecture container image.
#
# Builds for linux/amd64 and linux/arm64 from the same source with no
# architecture-specific branches. Nothing here pins an ISA: no -march flags, no
# x86_64 library paths, no prebuilt binaries.
#
# Build for the host architecture:
#     docker build -t jmodelica:dev .
#
# Build for both, as CI does:
#     docker buildx build --platform linux/amd64,linux/arm64 -t jmodelica:dev .
#
# Compile a model in the current directory to an FMU:
#     docker run --rm -v "$PWD:/work" jmodelica:dev \
#         -target=cs -version=2.0 -out=. MyModel.mo MyModel

# --- Stage 1: build ---------------------------------------------------------
# The JDK comes from Temurin, which publishes both architectures. jlink, which
# is only in a JDK, makes the small Java runtime that the image ships.
FROM eclipse-temurin:21-jdk AS jdk

FROM debian:bookworm-slim AS build

ENV DEBIAN_FRONTEND=noninteractive

# The solvers, BLAS and LAPACK are built by ThirdParty/CMakeLists.txt, which
# downloads their sources (ca-certificates is for that). gfortran is for LAPACK,
# binutils for jlink's --strip-debug.
RUN apt-get update && apt-get install --no-install-recommends -y \
        binutils \
        ca-certificates \
        cmake \
        g++ \
        gcc \
        gfortran \
        make \
        python3 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=jdk /opt/java/openjdk /opt/java/openjdk
ENV JAVA_HOME=/opt/java/openjdk \
    PATH=/opt/java/openjdk/bin:$PATH \
    GRADLE_USER_HOME=/tmp/gradle

WORKDIR /src
COPY . /src

RUN cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
    && cmake --build build --parallel \
    && ctest --test-dir build --output-on-failure --no-tests=error \
    && cmake --install build

RUN cd Compiler && ./gradlew --no-daemon assemble

# The same tree as in the release archives.
ARG VERSION=0-dev
RUN python3 tools/package_portable.py --version "${VERSION}" --staging /staging \
    && mv /staging/jmodelica-* /opt/jmodelica

# --- Stage 2: runtime -------------------------------------------------------
FROM debian:bookworm-slim AS runtime

ENV DEBIAN_FRONTEND=noninteractive

# A C compiler is part of the product: compiling a model to an FMU compiles the
# C code generated from it.
RUN apt-get update && apt-get install --no-install-recommends -y \
        g++ \
        gcc \
        libc6-dev \
        make \
    && rm -rf /var/lib/apt/lists/*

COPY --from=build /opt/jmodelica /opt/jmodelica
ENV PATH=/opt/jmodelica/bin:$PATH

# Proof that the image can do its job, on the architecture it is for.
COPY examples/simple_test.mo /tmp/check/simple_test.mo
RUN cd /tmp/check \
    && jmodelica -target=cs -version=2.0 -out=. simple_test.mo SimpleTest \
    && test -s SimpleTest.fmu \
    && rm -r /tmp/check

# Models are mounted here.
WORKDIR /work

# Non-root by default. Anything that needs to write must be a mounted volume.
RUN useradd --create-home --uid 1000 jmodelica
USER jmodelica

LABEL org.opencontainers.image.title="JModelica" \
      org.opencontainers.image.description="Modelica compiler and simulation platform" \
      org.opencontainers.image.source="https://github.com/JModelica/JModelica" \
      org.opencontainers.image.licenses="CPL-1.0 OR GPL-3.0"

ENTRYPOINT ["jmodelica"]
