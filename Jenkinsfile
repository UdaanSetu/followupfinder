pipeline {
    agent any

    environment {
        SERVICE_NAME = 'frontend'
        DOCKER_REPO = "aditya1961/followupfinder-frontend"
        HELM_DIR = "deployment/helm/followupfinder-frontend"
        GITOPS_BRANCH = "${env.GIT_BRANCH ?: env.BRANCH_NAME ?: 'feature/frontend'}"
    }

    stages {
        stage('Validate Pre-requisites') {
            steps {
                sh '''
                    if [ ! -f frontend/Dockerfile ]; then
                        echo "ERROR: frontend/Dockerfile does not exist."
                        exit 1
                    fi
                    if [ ! -d "${HELM_DIR}" ]; then
                        echo "ERROR: Helm chart ${HELM_DIR} does not exist."
                        exit 1
                    fi
                '''
            }
        }

        stage('Frontend Tests & Typecheck') {
            steps {
                sh '''
                    cp -r frontend frontend_test_build
                    rm -rf frontend_test_build/node_modules frontend_test_build/.next
                    cat << 'INNER_EOF' > frontend_test_build/Dockerfile.test
FROM node:22-alpine
WORKDIR /app
COPY . .
RUN npm ci || npm install
CMD ["sh", "-c", "npm run typecheck && npm test"]
INNER_EOF
                    docker build -f frontend_test_build/Dockerfile.test -t followupfinder-frontend-test:${BUILD_NUMBER} frontend_test_build
                    docker run --rm followupfinder-frontend-test:${BUILD_NUMBER}
                '''
            }
            post {
                always {
                    sh 'rm -rf frontend_test_build || true'
                }
            }
        }

        stage('Docker Build') {
            steps {
                sh '''
                    docker build \
                      --build-arg NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL:-https://followupfinder-api.anandkumarjarvis.in} \
                      -f frontend/Dockerfile \
                      -t ${DOCKER_REPO}:${BUILD_NUMBER} \
                      frontend
                '''
            }
        }

        stage('Docker Hub Push') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'dockerhub-followupfinder', passwordVariable: 'DOCKER_PASSWORD', usernameVariable: 'DOCKER_USERNAME')]) {
                    sh '''
                        set +x
                        echo "$DOCKER_PASSWORD" | docker login -u "$DOCKER_USERNAME" --password-stdin
                        set -x
                        docker push ${DOCKER_REPO}:${BUILD_NUMBER}
                    '''
                }
            }
        }

        stage('GitOps Commit') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'github-followupfinder', passwordVariable: 'GIT_PASSWORD', usernameVariable: 'GIT_USERNAME')]) {
                    sh '''
                        git config user.name "Jenkins CI"
                        git config user.email "jenkins@localhost"

                        sed -i "s/^  tag: .*/  tag: \\"${BUILD_NUMBER}\\"/" ${HELM_DIR}/values.yaml

                        if git diff --exit-code ${HELM_DIR}/values.yaml > /dev/null; then
                            echo "values.yaml already has the correct tag. No commit necessary."
                        else
                            git add ${HELM_DIR}/values.yaml
                            git commit -m "Update Frontend image tag to ${BUILD_NUMBER} [skip ci]"

                            set +x
                            TARGET_BRANCH=$(echo "${GITOPS_BRANCH}" | sed 's|^origin/||')
                            git push https://${GIT_USERNAME}:${GIT_PASSWORD}@github.com/UdaanSetu/followupfinder.git HEAD:${TARGET_BRANCH}
                            set -x
                        fi
                    '''
                }
            }
        }
    }

    post {
        success {
            echo "FollowUpFinder Frontend CI completed successfully. Image version: ${BUILD_NUMBER}"
        }
        failure {
            echo 'FollowUpFinder Frontend CI failed. See logs for details.'
        }
    }
}
