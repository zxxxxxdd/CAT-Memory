# Recreate two identical, data-only lunar civil-date tables with the platform calendar.
$ErrorActionPreference = 'Stop'
$c=[Globalization.ChineseLunisolarCalendar]::new()
$lines=New-Object 'System.Collections.Generic.List[string]'
foreach($y in 1901..2100){
    $leap=$c.GetLeapMonth($y)
    for($m=1;$m -le $c.GetMonthsInYear($y);$m++){
        $num=if($leap -gt 0 -and $m -gt $leap){$m-1}else{$m}
        $isLeap=[int]($m -eq $leap)
        $start=$c.ToDateTime($y,$m,1,0,0,0,0).ToString('yyyy-MM-dd',[Globalization.CultureInfo]::InvariantCulture)
        $lines.Add("$y,$num,$isLeap,$start,$($c.GetDaysInMonth($y,$m))")
    }
}
foreach($rel in 'whale_reader/lunar.csv','xj_continuity/_core/lunar.csv'){
    $path=Join-Path (Join-Path $PSScriptRoot '../xiaojing_memory/engine') $rel
    [IO.File]::WriteAllText($path,[string]::Join([char]10,$lines)+[char]10,[Text.UTF8Encoding]::new($false))
}
