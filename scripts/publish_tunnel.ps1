param(
    [ValidateSet("pinggy", "serveo", "localtunnel")]
    [string]$Provider = "pinggy",
    [int]$Port = 8000
)

Write-Host "FinSphere AI - FraudShield Tunnel Publisher" -ForegroundColor Cyan
Write-Host "Target: http://127.0.0.1:$Port  |  Provider: $Provider" -ForegroundColor Gray
if ($Port -eq 8000) {
    Write-Host "Exposed endpoints: /health, /api/v1/*, /mcp (Streamable HTTP), /sse, /ws/mcp" -ForegroundColor DarkGray
}

switch ($Provider) {
    "pinggy" {
        if (-not (Get-Command ssh -ErrorAction SilentlyContinue)) {
            throw "OpenSSH client (ssh) is not available on PATH."
        }
        ssh -p 443 -o StrictHostKeyChecking=accept-new -R0:localhost:$Port a.pinggy.io
    }
    "serveo" {
        if (-not (Get-Command ssh -ErrorAction SilentlyContinue)) {
            throw "OpenSSH client (ssh) is not available on PATH."
        }
        ssh -o StrictHostKeyChecking=accept-new -R 80:localhost:$Port serveo.net
    }
    "localtunnel" {
        if (-not (Get-Command npx.cmd -ErrorAction SilentlyContinue)) {
            throw "Node.js npx.cmd is not available on PATH."
        }
        npx.cmd localtunnel --port $Port
    }
}
