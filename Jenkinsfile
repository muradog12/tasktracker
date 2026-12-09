// CI-пайплайн TaskTracker (declarative pipeline).
//
// Стадии:  Info → Build test image → Lint → Unit tests → Build image → Smoke test → Push (опционально)
//
// Принцип: всё выполняется внутри Docker-контейнеров. От Jenkins нужен только
// docker CLI — ни Python, ни pytest на самом Jenkins ставить не надо.
// Те же команды можно запустить руками у себя в терминале.

pipeline {
    // Выполнять на любом доступном агенте (у нас пока один — сам Jenkins).
    agent any

    options {
        timestamps()                                   // время у каждой строки лога
        disableConcurrentBuilds()                      // не запускать две сборки одновременно
        buildDiscarder(logRotator(numToKeepStr: '20')) // хранить только 20 последних сборок
        timeout(time: 20, unit: 'MINUTES')             // зависшая сборка будет прервана
    }

    // GitHub не может достучаться до localhost (webhook), поэтому Jenkins
    // сам раз в ~5 минут проверяет, нет ли новых коммитов (SCM polling).
    // H — "hash": Jenkins выбирает минуту сам, чтобы разные джобы не стартовали одновременно.
    // Триггер начинает работать только ПОСЛЕ первого ручного запуска джобы.
    triggers {
        pollSCM('H/5 * * * *')
    }

    parameters {
        booleanParam(name: 'PUSH_IMAGE', defaultValue: false,
                     description: 'Запушить образ в Docker Hub (нужен credential dockerhub)')
        string(name: 'DOCKERHUB_REPO', defaultValue: '',
               description: 'Куда пушить, например: myuser/tasktracker')
    }

    environment {
        IMAGE_NAME = 'tasktracker'
    }

    stages {
        stage('Info') {
            steps {
                script {
                    // Тег образа: <номер сборки>-<короткий хеш коммита>, например 7-a1b2c3d.
                    // По тегу всегда понятно, из какого коммита и какой сборкой собран образ.
                    def shortSha = sh(script: 'git rev-parse --short HEAD', returnStdout: true).trim()
                    env.IMAGE_TAG = "${env.BUILD_NUMBER}-${shortSha}"
                    env.TEST_IMAGE = "${env.IMAGE_NAME}-test:${env.IMAGE_TAG}"
                    env.TEST_CONTAINER = "tt-unit-${env.BUILD_NUMBER}"
                }
                sh 'docker version'
                echo "Image tag: ${env.IMAGE_TAG}"
            }
        }

        stage('Build test image') {
            steps {
                // --target test: собрать только до стадии test в Dockerfile.
                sh 'docker build --target test -t "$TEST_IMAGE" .'
            }
        }

        stage('Lint') {
            steps {
                sh 'docker run --rm "$TEST_IMAGE" ruff check .'
            }
        }

        stage('Unit tests') {
            steps {
                // Без --rm: после тестов заберём из контейнера отчёт JUnit.
                sh '''
                    docker rm -f "$TEST_CONTAINER" >/dev/null 2>&1 || true
                    docker run --name "$TEST_CONTAINER" "$TEST_IMAGE" \
                        pytest -v --junitxml=/tmp/reports/junit.xml
                '''
            }
            post {
                always {
                    // post/always выполняется, даже если тесты упали — чтобы увидеть отчёт.
                    sh '''
                        mkdir -p reports
                        docker cp "$TEST_CONTAINER":/tmp/reports/junit.xml reports/junit.xml || true
                        docker rm -f "$TEST_CONTAINER" || true
                    '''
                    // Публикуем отчёт: в UI появится вкладка "Test Result" и график тестов.
                    junit allowEmptyResults: true, testResults: 'reports/junit.xml'
                }
            }
        }

        stage('Build image') {
            steps {
                // Прод-образ (последняя стадия Dockerfile — runtime).
                // Два тега: уникальный (для истории/деплоя) и latest (для удобства).
                sh '''
                    docker build \
                        --build-arg APP_VERSION="$IMAGE_TAG" \
                        -t "$IMAGE_NAME:$IMAGE_TAG" \
                        -t "$IMAGE_NAME:latest" \
                        .
                    docker image ls "$IMAGE_NAME"
                '''
            }
        }

        stage('Smoke test') {
            steps {
                sh './scripts/smoke_test.sh "$IMAGE_NAME:$IMAGE_TAG"'
            }
        }

        stage('Push') {
            // Стадия выполняется только если при запуске поставили галочку PUSH_IMAGE.
            when {
                expression { params.PUSH_IMAGE }
            }
            steps {
                script {
                    if (!params.DOCKERHUB_REPO?.trim()) {
                        error('Укажи параметр DOCKERHUB_REPO, например myuser/tasktracker')
                    }
                }
                // withCredentials достаёт логин/токен из хранилища Jenkins
                // (credential с ID "dockerhub") в переменные окружения. В логе они маскируются ****.
                withCredentials([usernamePassword(credentialsId: 'dockerhub',
                                                  usernameVariable: 'DOCKERHUB_USER',
                                                  passwordVariable: 'DOCKERHUB_TOKEN')]) {
                    // DOCKER_CONFIG в папке сборки: логин не сохраняется глобально в Jenkins.
                    // --password-stdin: токен не попадает в список процессов (ps) и историю.
                    sh '''
                        export DOCKER_CONFIG="$WORKSPACE/.docker"
                        echo "$DOCKERHUB_TOKEN" | docker login -u "$DOCKERHUB_USER" --password-stdin
                        docker tag "$IMAGE_NAME:$IMAGE_TAG" "$DOCKERHUB_REPO:$IMAGE_TAG"
                        docker tag "$IMAGE_NAME:$IMAGE_TAG" "$DOCKERHUB_REPO:latest"
                        docker push "$DOCKERHUB_REPO:$IMAGE_TAG"
                        docker push "$DOCKERHUB_REPO:latest"
                        docker logout
                    '''
                }
            }
        }
    }

    post {
        always {
            // Тестовый образ больше не нужен — удаляем, чтобы не копились.
            sh 'docker rmi "$TEST_IMAGE" >/dev/null 2>&1 || true'
            sh 'rm -rf "$WORKSPACE/.docker"'
        }
        success {
            echo "✅ Готово: образ ${env.IMAGE_NAME}:${env.IMAGE_TAG}"
        }
        failure {
            echo '❌ Сборка упала — смотри, на какой стадии, и лог этой стадии.'
        }
    }
}
