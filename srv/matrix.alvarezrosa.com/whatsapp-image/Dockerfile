ARG VERSION
FROM golang:1-alpine3.24 AS builder
ARG VERSION
RUN apk add --no-cache git ca-certificates build-base
RUN git clone --depth 1 --branch ${VERSION} https://github.com/mautrix/whatsapp /build
WORKDIR /build
COPY preferred-contact-name.patch /tmp/
RUN git apply /tmp/preferred-contact-name.patch && ./build.sh -tags goolm

FROM dock.mau.dev/mautrix/whatsapp:${VERSION}
COPY --from=builder /build/mautrix-whatsapp /usr/bin/mautrix-whatsapp
