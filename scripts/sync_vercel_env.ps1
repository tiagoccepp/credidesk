<#
.SYNOPSIS
  Securely syncs LLM environment variables from a local .env file or prompt into Vercel Production.
  Values are piped directly to the Vercel CLI and never echoed or written to git-tracked files.
#>
param(
    [string]$Scope = "colotiago8-1969s-projects",
    [string]$EnvFile = ".env"
)

$ErrorActionPreference = "Stop"
$TargetVars = @(
    "GROQ_API_KEYS",
    "GEMINI_API_KEYS",
    "LITELLM_BASE_URL",
    "LITELLM_API_KEY",
    "LITELLM_API_KEYS",
    "LITELLM_ROUTER_MODEL",
    "LITELLM_ROUTER_MODELS",
    "LITELLM_SYNTH_MODEL",
    "LITELLM_SYNTH_MODELS"
)

if (-not (Test-Path $EnvFile)) {
    Write-Error "File '$EnvFile' not found. Copy .env.example to .env and populate your keys first."
}

$entries = @{}
foreach ($line in Get-Content $EnvFile) {
    $trimmed = $line.Trim()
    if (-not $trimmed -or $trimmed.StartsWith("#")) { continue }
    $idx = $trimmed.IndexOf("=")
    if ($idx -lt 1) { continue }
    $k = $trimmed.Substring(0, $idx).Trim()
    $v = $trimmed.Substring($idx + 1).Trim().Trim('"').Trim("'")
    if ($v) { $entries[$k] = $v }
}

$updated = 0
foreach ($name in $TargetVars) {
    if (-not $entries.ContainsKey($name)) { continue }
    Write-Host "Syncing $name to Vercel (production)..."
    $entries[$name] | npx --yes vercel@latest env add $name production --force --scope $Scope | Out-Null
    $updated++
}

if ($updated -eq 0) {
    Write-Warning "No non-empty target keys found in $EnvFile."
    exit 1
}

Write-Host "Synced $updated variable(s). Run 'npx vercel deploy --prod --scope $Scope' to apply."
