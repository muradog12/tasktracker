# Образ Jenkins для локальной лаборатории.
#
# Берём официальный jenkins/jenkins:lts-jdk21 и добавляем:
#   1. docker CLI + buildx — чтобы пайплайн мог выполнять `docker build/run`.
#      Сам Docker daemon НЕ ставим: Jenkins будет обращаться к daemon'у
#      Docker Desktop на Mac через смонтированный сокет /var/run/docker.sock
#      (см. jenkins/docker-compose.yml). Это называется "Docker outside of Docker".
#   2. Плагины из plugins.txt — чтобы не ставить их руками через UI
#      и получать одинаковый Jenkins при каждой пересборке.
FROM jenkins/jenkins:lts-jdk21

# Устанавливать пакеты можно только от root.
USER root

# Официальный способ установки Docker CLI из репозитория Docker для Debian:
# https://docs.docker.com/engine/install/debian/
#   - добавляем GPG-ключ репозитория (им подписаны пакеты);
#   - добавляем сам репозиторий (архитектура amd64/arm64 определяется автоматически,
#     на Mac M2 будет arm64);
#   - ставим только клиент (docker-ce-cli) и плагин buildx (нужен для `docker build`).
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl \
 && install -m 0755 -d /etc/apt/keyrings \
 && curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc \
 && chmod a+r /etc/apt/keyrings/docker.asc \
 && . /etc/os-release \
 && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian ${VERSION_CODENAME} stable" \
      > /etc/apt/sources.list.d/docker.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends docker-ce-cli docker-buildx-plugin \
 && rm -rf /var/lib/apt/lists/*

# Возвращаемся к обычному пользователю jenkins для установки плагинов.
USER jenkins

# jenkins-plugin-cli — официальная утилита: скачивает плагины и их зависимости.
COPY plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt
