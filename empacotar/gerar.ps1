# Gera do zero os arquivos de download, em empacotar\saida:
#   UpaBuild.msi           instalador
#   UpaBuild-Setup.exe     o mesmo .msi embalado: é o que o programa até a 1.8.2 baixa para se atualizar
#   UpaBuild-Portable.zip  versão portátil: descompacte e abra
# Precisa de: Python 3.12 (comando `py`), Node.js e Git. Na primeira vez baixa o PoB2 (~800 MB).
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$versaoPob = "v0.26.0"
function Confirmar($etapa) { if ($LASTEXITCODE -ne 0) { throw "Falhou: $etapa" } }

if (-not (Test-Path "$raiz\motor\pob2\src\HeadlessWrapper.lua")) {
    git clone --depth 1 --branch $versaoPob https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2 "$raiz\motor\pob2"; Confirmar "baixar o PoB2"
}
$py = "$PSScriptRoot\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { py -3.12 -m venv "$PSScriptRoot\.venv"; Confirmar "criar o ambiente Python" }
& $py -m pip install -q --disable-pip-version-check -r "$PSScriptRoot\requisitos.txt"; Confirmar "instalar as dependências"

Push-Location "$raiz\frontend"
try {
    if (-not (Test-Path node_modules)) { npm ci; Confirmar "npm ci" }
    npm run build; Confirmar "compilar a tela"
} finally { Pop-Location }

# Começa limpo, para não sobrar arquivo de uma versão anterior
if (Test-Path "$PSScriptRoot\saida") { Remove-Item "$PSScriptRoot\saida" -Recurse -Force }
Push-Location $PSScriptRoot
try {
    & $py setup.py build_exe; Confirmar "gerar o programa"
    & $py limpar.py saida\programa; Confirmar "limpar o programa"
    & $py setup.py bdist_msi --skip-build; Confirmar "gerar o instalador"
} finally { Pop-Location }

$saida = "$PSScriptRoot\saida"
# Setup.exe: o .msi dentro de um executável do IExpress, que já vem no Windows. Fica com o ícone genérico dele:
# trocar o ícone depois de pronto fez o Defender acusar o arquivo da 1.8.2 (Wacatac.B!ml).
$sed = @"
[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=0
HideExtractAnimation=1
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=
DisplayLicense=
FinishMessage=
TargetName=$saida\UpaBuild-Setup.exe
FriendlyName=UpaBuild
AppLaunched=msiexec.exe /i UpaBuild.msi
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
SourceFiles=SourceFiles
[SourceFiles]
SourceFiles0=$saida\
[SourceFiles0]
UpaBuild.msi=
"@
Set-Content "$saida\setup.sed" $sed -Encoding Default
# o IExpress não aceita caminho entre aspas: roda dentro da pasta e recebe só o nome do arquivo
Start-Process "$env:SystemRoot\System32\iexpress.exe" -ArgumentList "/N", "/Q", "setup.sed" -WorkingDirectory $saida -Wait
if (-not (Test-Path "$saida\UpaBuild-Setup.exe")) { throw "Falhou: gerar o Setup.exe" }

# Portable.zip: o mesmo programa, com a marca que faz os dados ficarem na própria pasta
Set-Content "$saida\programa\portatil.txt" "Versão portátil: os dados do painel ficam na pasta meus-dados, ao lado deste arquivo." -Encoding UTF8
Rename-Item "$saida\programa" "UpaBuild"
& $py -c "import shutil,sys; shutil.make_archive(sys.argv[1], 'zip', sys.argv[2], 'UpaBuild')" "$saida\UpaBuild-Portable" $saida; Confirmar "gerar o zip"
& $py "$PSScriptRoot\conferir.py" $saida; Confirmar "conferir que não há dados deste computador"

# O Defender examina os downloads: o que ele acusar aqui seria apagado no computador de quem baixar
$defender = "$env:ProgramFiles\Windows Defender\MpCmdRun.exe"
if (Test-Path $defender) {
    foreach ($nome in "UpaBuild.msi", "UpaBuild-Setup.exe", "UpaBuild-Portable.zip") {
        $exame = & $defender -Scan -ScanType 3 -File "$saida\$nome" -DisableRemediation
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path "$saida\$nome")) { throw "Falhou: exame do Defender em $nome`n$($exame -join "`n")" }
        "Defender: $nome sem ameaças"
    }
} else { Write-Warning "Sem o Defender neste computador: examine os downloads antes de publicar." }

Get-ChildItem "$saida\UpaBuild.msi", "$saida\*-Setup.exe", "$saida\*-Portable.zip" | ForEach-Object { "Pronto: $($_.Name) ($([math]::Round($_.Length / 1MB)) MB)  SHA-256 $((Get-FileHash $_.FullName).Hash)" }
