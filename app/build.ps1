param([string]$Sdk,[string]$Output,[switch]$StageOnly)
$ErrorActionPreference='Stop'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}
$base=Split-Path $PSScriptRoot -Parent
$petName=[string]::Concat([char]0x963F,[char]0x857E,[char]0x5947,[char]0x8BFA,[char]0x684C,[char]0x5BA0,'.exe')
if(!$Output){$Output=Join-Path $base 'ArlecchinoPet.exe'}
$work=Join-Path ([IO.Path]::GetTempPath()) ('ArlecchinoPet-build-'+[guid]::NewGuid().ToString('N'))
[void](New-Item -Path $work -ItemType Directory)
if(!$Sdk){
  $package=Join-Path $work 'sdk.zip'
  Invoke-WebRequest -UseBasicParsing 'https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.2903.40/microsoft.web.webview2.1.0.2903.40.nupkg' -OutFile $package
  if((Get-FileHash $package).Hash -ne 'EF128016DD1E51C59178C827ED5B8AA3322C57AFA8675D930F8109505542AD74'){throw 'SDK checksum failed'}
  $Sdk=Join-Path $work 'sdk'
  Expand-Archive -LiteralPath $package -DestinationPath $Sdk
}
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.IO.Compression.FileSystem
$icon=Join-Path $work 'studio.ico'
$bytes=[IO.BinaryWriter]::new([IO.File]::Create($icon))
$bytes.Write([uint16]0);$bytes.Write([uint16]1)
$sizes=16,24,32,48,64,128,256
$bytes.Write([uint16]$sizes.Count)
$offset=6+16*$sizes.Count
$parts=@()
foreach($n in $sizes){
 $b=[Drawing.Bitmap]::new($n,$n)
 $g=[Drawing.Graphics]::FromImage($b)
 $g.SmoothingMode='AntiAlias'
 $g.ScaleTransform($n/256,$n/256)
 $tile=[Drawing.Drawing2D.GraphicsPath]::new()
 $tile.AddArc(6,6,110,110,180,90)
 $tile.AddArc(140,6,110,110,270,90)
 $tile.AddArc(140,140,110,110,0,90)
 $tile.AddArc(6,140,110,110,90,90)
 $tile.CloseFigure()
 $gradient=[Drawing.Drawing2D.LinearGradientBrush]::new([Drawing.Point]::new(30,0),[Drawing.Point]::new(235,256),[Drawing.Color]::FromArgb(138,46,72),[Drawing.Color]::FromArgb(38,12,26))
 $g.FillPath($gradient,$tile)
 $moon=[Drawing.Drawing2D.GraphicsPath]::new()
 $moon.AddBezier(157,42,19,16,4,222,141,216)
 $moon.AddBezier(141,216,180,214,206,188,217,153)
 $moon.AddBezier(217,153,144,220,52,94,157,42)
 $g.FillPath([Drawing.Brushes]::MintCream,$moon)
 $star=[Drawing.Drawing2D.GraphicsPath]::new()
 $star.AddBezier(167,51,172,90,178,97,212,105)
 $star.AddBezier(212,105,178,110,172,120,167,157)
 $star.AddBezier(167,157,162,120,155,110,122,105)
 $star.AddBezier(122,105,155,97,162,90,167,51)
 $accent=[Drawing.SolidBrush]::new([Drawing.Color]::FromArgb(255,214,170))
 $g.FillPath($accent,$star)
 $ms=[IO.MemoryStream]::new()
 $b.Save($ms,[Drawing.Imaging.ImageFormat]::Png)
 $data=$ms.ToArray()
 $bytes.Write([byte]($n%256));$bytes.Write([byte]($n%256))
 $bytes.Write([uint16]0);$bytes.Write([uint16]1);$bytes.Write([uint16]32)
 $bytes.Write([int]$data.Length);$bytes.Write([int]$offset)
 $offset+=$data.Length
 $parts+=,$data
 foreach($o in $ms,$accent,$star,$moon,$gradient,$tile,$g,$b){$o.Dispose()}
}
foreach($data in $parts){$bytes.Write([byte[]]$data)}
$bytes.Dispose()
$core=Join-Path $Sdk 'lib\net462\Microsoft.Web.WebView2.Core.dll'
$forms=Join-Path $Sdk 'lib\net462\Microsoft.Web.WebView2.WinForms.dll'
$native=Join-Path $Sdk 'runtimes\win-x64\native\WebView2Loader.dll'
$compiler=Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $compiler /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 "/out:$Output" "/win32icon:$icon" "/win32manifest:$PSScriptRoot\app.manifest" /r:System.IO.Compression.dll /r:System.Windows.Forms.dll /r:System.Drawing.dll /r:System.Web.Extensions.dll "/r:$core" "/r:$forms" "/resource:$core,Microsoft.Web.WebView2.Core.dll" "/resource:$forms,Microsoft.Web.WebView2.WinForms.dll" "/resource:$native,WebView2Loader.dll" "$PSScriptRoot\Pet.cs"
if($LASTEXITCODE){throw "Compiler error $LASTEXITCODE"}
if(!$StageOnly){Copy-Item -LiteralPath $Output -Destination (Join-Path $base $petName) -Force}
Get-Item -LiteralPath $Output | Select-Object FullName, Length
