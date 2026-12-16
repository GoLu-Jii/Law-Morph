# Run from PowerShell on Windows x64. Downloads are cached under the project data directory.
$ErrorActionPreference = 'Stop'
$modelDir = Join-Path (Split-Path $PSScriptRoot -Parent) 'data/model'
New-Item -Path $modelDir -ItemType Directory -Force | Out-Null

function Get-CheckedFile([string]$url, [string]$name, [string]$sha256) {
    $target = Join-Path $modelDir $name
    if ((Test-Path -LiteralPath $target) -and (Get-FileHash -LiteralPath $target).Hash -eq $sha256) {
        return $target
    }
    $partial = "$target.part"
    & curl.exe --fail --location --retry 2 --output $partial $url
    if ($LASTEXITCODE -ne 0 -or (Get-FileHash -LiteralPath $partial).Hash -ne $sha256) {
        throw "Download or checksum verification failed for $name."
    }
    Move-Item -LiteralPath $partial -Destination $target -Force
    return $target
}

$build = 'b13361'
$archive = "llama-$build-bin-win-cpu-x64.zip"
$zip = Get-CheckedFile "https://github.com/ggml-org/llama.cpp/releases/download/$build/$archive" $archive '1F5697DE2E5A40AEDC7AC3397603E1FF48BABF8EE0E9FDABBB48155E68BA30DD'
$name = 'qwen2.5-0.5b-instruct-q4_k_m.gguf'
$model = Get-CheckedFile "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/$name" $name '74A4DA8C9FDBCD15BD1F6D01D621410D31C6FC00986F5EB687824E7B93D7A9DB'
$bin = Join-Path $modelDir "llama-$build"
if (!(Test-Path -LiteralPath (Join-Path $bin 'llama-server.exe'))) {
    Expand-Archive -LiteralPath $zip -DestinationPath $bin -Force
}
& (Join-Path $bin 'llama-server.exe') -m $model --alias law-morph --host 127.0.0.1 --port 8081 -t 6 -c 8192 -np 1
exit $LASTEXITCODE
