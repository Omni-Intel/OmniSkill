# Sourced only by normal setup-windows.ps1 after user confirmed Runtime setup.
# No Python or custom signature is required for this initial official HTTPS acquisition.
function Get-OmniOfficialAsset([string]$url,[long]$limit,[string]$outPath='') {
    if ([Net.ServicePointManager]::ServerCertificateValidationCallback) {throw 'Custom TLS validation refused.'}
    $original=[Uri]$url;$uri=$original
    if($original.Host -cne 'github.com' -or !$original.AbsolutePath.StartsWith('/Omni-Intel/OmniRuntime/releases/')) {throw 'Invalid official source'}
    for ($attempt=0;$attempt -lt 6;$attempt++) {
        if ($uri.Scheme -cne 'https' -or !$uri.IsDefaultPort -or $uri.UserInfo -or $uri.Fragment) {throw 'Invalid release URL'}
        $request=[Net.HttpWebRequest]::Create($uri)
        $request.AllowAutoRedirect=$false;$request.UseDefaultCredentials=$false;$request.Credentials=$null
        $request.Timeout=25000;$request.ReadWriteTimeout=25000
        $response=$request.GetResponse()
        try {
            if ([int]$response.StatusCode -in @(301,302,303,307,308)) {
                $next=[Uri]::new($uri,$response.Headers['Location'])
                if ($next.Host -ceq 'github.com') {
                    $indexRedirect=($original.AbsolutePath -ceq '/Omni-Intel/OmniRuntime/releases/latest/download/omni-runtime-api1-windows-x64.json' -and $next.AbsolutePath -cmatch '^/Omni-Intel/OmniRuntime/releases/download/[A-Za-z0-9][A-Za-z0-9._-]{0,127}/omni-runtime-api1-windows-x64[.]json$')
                    if ($next.Query -or ($next.AbsolutePath -cne $original.AbsolutePath -and !$indexRedirect)) {throw 'Unexpected release redirect'}
                } elseif ($next.Host -cnotin @('objects.githubusercontent.com','release-assets.githubusercontent.com') -or !$next.AbsolutePath.StartsWith('/github-production-release-asset/')) {throw 'Unexpected release host'}
                $uri=$next;continue
            }
            if ([int]$response.StatusCode -ne 200 -or $response.ContentLength -gt $limit -or ($outPath -and $response.ContentLength -ge 0 -and $response.ContentLength -ne $limit)) {throw 'Release length invalid'}
            $stream=$response.GetResponseStream()
            $output=if($outPath){[IO.File]::Open($outPath,'CreateNew','Write','None')}else{[IO.MemoryStream]::new()}
            try {
                $buffer=New-Object byte[] 131072;$total=[long]0;$prev=-1
                while (($n=$stream.Read($buffer,0,$buffer.Length)) -gt 0) {
                    $total+=$n;if ($total -gt $limit) {throw 'Release exceeds declared size'}
                    $output.Write($buffer,0,$n)
                    if ($outPath) {
                        $pct=[int][Math]::Floor(100.0*$total/$limit)
                        if ($pct -ne $prev) {[Console]::Error.WriteLine("Runtime download: $pct%");$prev=$pct}
                    }
                }
                if (!$outPath) {return [Text.Encoding]::UTF8.GetString($output.ToArray())}
                if ($total -ne $limit) {throw 'Incomplete Runtime download'}
            } finally {$stream.Dispose();$output.Dispose()}
            return
        } finally {$response.Dispose()}
    }
    throw 'Release redirects exhausted'
}
function Install-OmniOfficialRuntime([string]$local) {
    if (!$InstallConfirmed -or $PrintInterpreter) {throw 'Confirm Runtime installation first.'}
    $base='https://github.com/Omni-Intel/OmniRuntime/releases/'
    $doc=(Get-OmniOfficialAsset ($base+'latest/download/omni-runtime-api1-windows-x64.json') 32768)|ConvertFrom-Json
    $names=@($doc.PSObject.Properties.Name)
    if ($names.Count -ne 8 -or @(@('schema','api','platform','version','size','sha256','manifest','relay')|Where-Object {$_ -cnotin $names}).Count) {throw 'Invalid official Runtime index'}
    if ($doc.schema -cne 'omni.runtime.latest/2' -or $doc.api -cne '1.0' -or $doc.platform -cne 'windows-x64' -or
        $doc.version -isnot [string] -or $doc.version -cnotmatch '^[0-9]{1,8}([.][0-9]{1,8}){3}$' -or
        ($doc.size -isnot [int] -and $doc.size -isnot [long]) -or $doc.size -le 0 -or $doc.size -gt 268435456 -or
        @(@($doc.sha256,$doc.manifest,$doc.relay)|Where-Object {$_ -isnot [string] -or $_ -cnotmatch '^[a-f0-9]{64}$'}).Count) {throw 'Unsupported Runtime release index'}
    $parent=[IO.DirectoryInfo]$local;Confirm-Protected $parent
    $stage=$parent.CreateSubdirectory('OmniSkillSetup-'+[Guid]::NewGuid().ToString('N'))
    try {
        Confirm-Protected $stage
        $name='OmniRuntime-'+$doc.version+'-windows-x64.exe'
        $asset=Join-Path $stage.FullName $name
        Get-OmniOfficialAsset ($base+'download/v'+$doc.version+'/'+$name) $doc.size $asset
        Confirm-Protected ([IO.FileInfo]$asset)
        if ((Get-FileHash -LiteralPath $asset -Algorithm SHA256).Hash.ToLowerInvariant() -cne $doc.sha256) {throw 'Runtime SHA-256 mismatch'}
        if (Test-Path -LiteralPath (Join-Path $local 'OmniRuntime\api-1.json')) {throw 'Runtime installation changed; recheck before retrying.'}
        [Console]::Error.WriteLine('Installing official Runtime and its bundled Python...')
        # ShellExecute is the normal OS launch, including system security prompts.
        $process=Start-Process -FilePath $asset -WorkingDirectory $stage.FullName -PassThru -Wait
        if ($process.ExitCode -ne 0) {throw 'Runtime installer did not complete.'}
        $receiptPath=Join-Path $local 'OmniRuntime\api-1.json'
        Confirm-Protected ([IO.FileInfo]$receiptPath)
        $receipt=Get-Content -LiteralPath $receiptPath -Raw -Encoding UTF8|ConvertFrom-Json
        if ($receipt.schema -cne 'omni.runtime.binding/2' -or $receipt.version -cne $doc.version -or $receipt.manifest -cne $doc.manifest -or $receipt.relay -cne $doc.relay) {throw 'Runtime installed inventory does not match index'}
    } finally {if (Test-Path -LiteralPath $stage.FullName){[IO.Directory]::Delete($stage.FullName,$true)}}
}
