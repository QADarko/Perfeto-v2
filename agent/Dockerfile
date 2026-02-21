# Perfeto private load agent. Run inside your network; connects to control plane via token.
FROM python:3.11-slim

WORKDIR /app

# Install project (perfeto) so agent can import it. Use same constraints as main app.
COPY perfeto/ ./perfeto/
COPY agent/ ./agent/
# No extra deps; perfeto uses stdlib urllib

ENV PYTHONPATH=/app
ENV PERFETO_AGENT_TOKEN=""
ENV PERFETO_CONTROL_PLANE_URL="http://localhost:8000"
ENV PERFETO_AGENT_POLL_INTERVAL=10
ENV PERFETO_AGENT_MAX_CONCURRENT=1

ENTRYPOINT ["python", "-u", "agent/run_agent.py"]
