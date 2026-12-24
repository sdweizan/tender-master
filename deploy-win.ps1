# =============================================================================
# deploy-win.ps1  Tender Master (招投标大师) Windows 一键部署脚本
# =============================================================================
# 用法（在目标 Windows 机器上以管理员身份运行）：
#   powershell -ExecutionPolicy Bypass -File .\deploy-win.ps1
#   powershell -ExecutionPolicy Bypass -File .\deploy-win.ps1 -DeepSeekKey "sk-xxxx"
#
# 说明：
#   - 全程幂等：已装好的组件会自动跳过，可重复运行
#   - 下载源默认走国内镜像（github 用 gh-proxy，pip 用清华，npm 用 npmmirror）
#   - MongoDB 注册为 Windows 服务，console/master/worker 注册为开机计划任务
# =============================================================================

param(
    [string]$Repo        = "https://gh-proxy.com/https://github.com/sdweizan/tender-master.git",
    [string]$InstallDir  = "C:\tender-master",
    [string]$DeepSeekKey = "",          # DeepSeek API Key（可选，留空则稍后手动填 .env）
    [string]$ApiHost     = "0.0.0.0",
    [int]$ConsolePort    = 8788,
    [int]$ApiPort        = 8787,
    [string]$PyMirror    = "https://pypi.tuna.tsinghua.edu.cn/simple",
    [string]$NpmMirror   = "https://registry.npmmirror.com"
)

$ErrorActionPreference = "Continue"
$ProgressPreference    = "SilentlyContinue"

# ---- 版本与下载地址（按需可改）----
$PyVer    = "3.12.7"
$PyExe    = "https://www.python.org/ftp/python/$PyVer/python-$PyVer-amd64.exe"
$GitExe   = "https://npmmirror.com/mirrors/git-for-windows/v2.47.1.windows.2/Git-2.47.1.2-64-bit.exe"
$NodeZip  = "https://npmmirror.com/mirrors/node/v20.18.0/node-v20.18.0-win-x64.zip"
$ChromeExe= "https://dl.google.com/chrome/install/latest/chrome_installer.exe"
$VcRedist = "https://aka.ms/vs/17/release/vc_redist.x64.exe"
$MongoZip = "https://fastdl.mongodb.org/windows/mongodb-windows-x86_64-7.0.14.zip"

$PyDir   = "C:\Program Files\Python312\python.exe"
$GitCmd  = "C:\Program Files\Git\cmd\git.exe"
$NodeDir = "C:\Nodejs"
$Chrome  = "C:\Program Files\Google\Chrome\Application\chrome.exe"
$MongoDir= "C:\MongoDB"
$Tmp     = "C:\Windows\Temp"

function Log($msg) { Write-Host ("[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $msg) -ForegroundColor Cyan }
function Ok($msg)   { Write-Host ("    OK  {0}" -f $msg) -ForegroundColor Green }
function Skip($msg) { Write-Host ("   SKIP {0}" -f $msg) -ForegroundColor DarkGray }
function Warn($msg) { Write-Host ("   WARN {0}" -f $msg) -ForegroundColor Yellow }

function Download($url, $dest) {
    if (Test-Path $dest) { return $true }
    curl.exe -L -s --retry 3 --connect-timeout 30 -o $dest $url
    return ((Test-Path $dest) -and (Get-Item $dest).Length -gt 1000000)
}

# =============================================================================
Log "== 1. Python $PyVer =="
if (Test-Path $PyDir) { Skip "Python 已存在" }
else {
    if (Download $PyExe "$Tmp\python.exe") {
        Start-Process -FilePath "$Tmp\python.exe" -ArgumentList "/quiet","InstallAllUsers=1","PrependPath=1","Include_test=0" -Wait
        Start-Sleep 3
        if (Test-Path $PyDir) { Ok "Python 安装完成" } else { Warn "Python 安装后未找到，请检查" }
    } else { Warn "Python 下载失败" }
}

# =============================================================================
Log "== 2. Git =="
if (Test-Path $GitCmd) { Skip "Git 已存在" }
else {
    if (Download $GitExe "$Tmp\git.exe") {
        Start-Process -FilePath "$Tmp\git.exe" -ArgumentList "/VERYSILENT","/NORESTART","/NOCANCEL","/SP-" -Wait
        Start-Sleep 2
        if (Test-Path $GitCmd) { Ok "Git 安装完成" } else { Warn "Git 安装后未找到" }
    } else { Warn "Git 下载失败" }
}

# =============================================================================
Log "== 3. Google Chrome =="
if (Test-Path $Chrome) { Skip "Chrome 已存在" }
else {
    if (Download $ChromeExe "$Tmp\chrome.exe") {
        Start-Process -FilePath "$Tmp\chrome.exe" -ArgumentList "/silent","/install" -Wait
        Start-Sleep 3
        if (Test-Path $Chrome) { Ok "Chrome 安装完成" } else { Warn "Chrome 安装后未找到" }
    } else { Warn "Chrome 下载失败" }
}

# =============================================================================
Log "== 4. Node.js =="
if (Test-Path "$NodeDir\node.exe") { Skip "Node 已存在" }
else {
    if (Download $NodeZip "$Tmp\node.zip") {
        New-Item -ItemType Directory -Force -Path $NodeDir | Out-Null
        tar.exe -xf "$Tmp\node.zip" -C $NodeDir --strip-components=1
        if (Test-Path "$NodeDir\node.exe") { Ok "Node 安装完成" } else { Warn "Node 解压失败" }
    } else { Warn "Node 下载失败" }
}

# =============================================================================
Log "== 5. VC++ 运行库（MongoDB 依赖）=="
if (Test-Path "C:\Windows\System32\vcruntime140.dll") { Skip "VC++ 已存在" }
else {
    if (Download $VcRedist "$Tmp\vc_redist.x64.exe") {
        Start-Process -FilePath "$Tmp\vc_redist.x64.exe" -ArgumentList "/install","/quiet","/norestart" -Wait
        Start-Sleep 3
        if (Test-Path "C:\Windows\System32\vcruntime140.dll") { Ok "VC++ 安装完成" } else { Warn "VC++ 安装后未找到" }
    } else { Warn "VC++ 下载失败" }
}

# =============================================================================
Log "== 6. MongoDB 7.0（注册为 Windows 服务）=="
if (Test-Path "$MongoDir\bin\mongod.exe") { Skip "MongoDB 已存在" }
else {
    if (Download $MongoZip "$Tmp\mongodb.zip") {
        New-Item -ItemType Directory -Force -Path "$MongoDir","$MongoDir\data","$MongoDir\log" | Out-Null
        tar.exe -xf "$Tmp\mongodb.zip" -C $MongoDir --strip-components=1
        if (Test-Path "$MongoDir\bin\mongod.exe") { Ok "MongoDB 解压完成" } else { Warn "MongoDB 解压失败" }
    } else { Warn "MongoDB 下载失败" }
}

$mongoSvc = Get-Service MongoDB -ErrorAction SilentlyContinue
if (-not $mongoSvc) {
    & "$MongoDir\bin\mongod.exe" --dbpath "$MongoDir\data" --logpath "$MongoDir\log\mongod.log" --bind_ip 127.0.0.1 --serviceName MongoDB --serviceDisplayName "MongoDB Server" --install | Out-Null
    Ok "MongoDB 服务已注册"
}
Start-Service MongoDB -ErrorAction SilentlyContinue
if ((Get-Service MongoDB -ErrorAction SilentlyContinue).Status -eq "Running") { Ok "MongoDB 运行中" } else { Warn "MongoDB 未运行" }

# =============================================================================
Log "== 7. 克隆代码 =="
if (Test-Path "$InstallDir\manage.py") {
    Skip "代码已存在：$InstallDir"
    Set-Location $InstallDir
    & $GitCmd remote set-url origin $Repo
    & $GitCmd pull origin main 2>&1 | Out-Null
} else {
    & $GitCmd clone $Repo $InstallDir 2>&1 | Select-Object -Last 2
    if (Test-Path "$InstallDir\manage.py") { Ok "代码克隆完成" } else { Warn "代码克隆失败" }
}

# =============================================================================
Log "== 8. Python 依赖 =="
Set-Location $InstallDir
& $PyDir -m pip install -r requirements.txt -i $PyMirror *> "$InstallDir\pip-install.log"
& $PyDir -c "import pymongo,fastapi,selenium,ddddocr,pdfplumber" 2>&1 | Out-Null
if ($LASTEXITCODE -eq 0) { Ok "依赖安装完成" } else { Warn "依赖安装可能不完整，见 pip-install.log" }

# =============================================================================
Log "== 9. 构建前端 =="
$env:Path = "$NodeDir;" + $env:Path
Set-Location "$InstallDir\console\web"
npm config set registry $NpmMirror
if (-not (Test-Path "$InstallDir\console\web\dist\index.html")) {
    npm install *> "$InstallDir\npm-install.log"
    npm run build *> "$InstallDir\npm-build.log"
}
if (Test-Path "$InstallDir\console\web\dist\index.html") { Ok "前端构建完成" } else { Warn "前端构建失败" }

# =============================================================================
Log "== 10. 配置 .env =="
Set-Location $InstallDir
$envContent = @"
MONGO_HOST=localhost
MONGO_PORT=27017
MONGO_USER=
MONGO_PASS=

DB_NAME=yuedongData
COLLECTION_NAME=tender_data
LOG_COLLECTION_NAME=tender_datalog

COLLECT_DB=six_collect
PROCESS_DB=six_process
SERVE_DB=six_serve

CRAWL_LOOKBACK_DAYS=14
CRAWL_MAX_PAGES=40
CRAWL_HEADLESS=1
CRAWL_BROWSER=undetected
CRAWL_FINGERPRINT=fixed
CRAWL_WINDOW=1920,1080
CRAWL_LANG=zh-CN,zh
CRAWL_TIMEZONE=Asia/Shanghai

YESCAPTCHA_CLIENT_KEY=
YESCAPTCHA_API_URL=https://api.yescaptcha.com

CFCPN_USERNAME=
CFCPN_PASSWORD=

QIANLIMA_USERNAME=
QIANLIMA_PASSWORD=

NODE_ID=local-1
API_HOST=$ApiHost
API_PORT=$ApiPort
CONSOLE_PORT=$ConsolePort

DEEPSEEK_API_KEY=$DeepSeekKey
PROCESS_PIPELINE=processing.ai:DeepSeekEnrich
"@
[System.IO.File]::WriteAllText("$InstallDir\.env", $envContent, (New-Object System.Text.UTF8Encoding($false)))
Ok ".env 已写入（UTF-8）"

# =============================================================================
Log "== 11. 注册开机自启计划任务 =="
$a1 = New-ScheduledTaskAction -Execute $PyDir -Argument "$InstallDir\manage.py console" -WorkingDirectory $InstallDir
$a2 = New-ScheduledTaskAction -Execute $PyDir -Argument "$InstallDir\manage.py master"  -WorkingDirectory $InstallDir
$a3 = New-ScheduledTaskAction -Execute $PyDir -Argument "$InstallDir\manage.py work"    -WorkingDirectory $InstallDir
$t  = New-ScheduledTaskTrigger -AtStartup
Register-ScheduledTask -TaskName 'tender-console' -Action $a1 -Trigger $t -User 'SYSTEM' -RunLevel Highest -Force | Out-Null
Register-ScheduledTask -TaskName 'tender-master'  -Action $a2 -Trigger $t -User 'SYSTEM' -RunLevel Highest -Force | Out-Null
Register-ScheduledTask -TaskName 'tender-work'    -Action $a3 -Trigger $t -User 'SYSTEM' -RunLevel Highest -Force | Out-Null
Ok "计划任务已注册"

# =============================================================================
Log "== 12. 放行防火墙端口 =="
netsh advfirewall firewall add rule name="tender-console" dir=in action=allow protocol=TCP localport=$ConsolePort | Out-Null
netsh advfirewall firewall add rule name="tender-api"     dir=in action=allow protocol=TCP localport=$ApiPort     | Out-Null
Ok "防火墙规则已添加"

# =============================================================================
Log "== 13. 启动服务 =="
Start-ScheduledTask -TaskName 'tender-console' -ErrorAction SilentlyContinue
Start-ScheduledTask -TaskName 'tender-master'  -ErrorAction SilentlyContinue
Start-ScheduledTask -TaskName 'tender-work'    -ErrorAction SilentlyContinue
Start-Sleep 12

$ports = (Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in $ConsolePort, $ApiPort, 27017 } | Select-Object -ExpandProperty LocalPort -Unique) -join ", "
Ok "监听端口: $ports"

Write-Host ""
Write-Host ("=" * 60) -ForegroundColor Green
Write-Host (" 部署完成！" ) -ForegroundColor Green
Write-Host ("  管理台: http://{0}:{1}/" -f (hostname), $ConsolePort) -ForegroundColor White
Write-Host ("  API  : http://{0}:{1}/docs" -f (hostname), $ApiPort) -ForegroundColor White
Write-Host ("  若 DeepSeek Key 未传参，请手动编辑 $InstallDir\.env 填入" ) -ForegroundColor Yellow
Write-Host ("=" * 60) -ForegroundColor Green
