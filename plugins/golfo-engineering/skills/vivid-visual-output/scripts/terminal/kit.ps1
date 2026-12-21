# Kit de terminal para PowerShell 7 y Windows PowerShell 5.1. Cargarlo con:
#   . "$PSScriptRoot/kit.ps1" -Invocation $MyInvocation
# Uso y funciones: references/terminal.md, seccion 8. El recuadro, la tabla que entra en el ancho y la apilada
# salen iguales que en kit.mjs, kit.py y kit.sh. Limite conocido: una tabla que no entra se apila sin probar antes a
# partir celdas, como hacen Node y Python. Todo cambio de esas salidas va en los cuatro kits, con su caso en tests/terminal-kit-shell.test.mjs.
# Solo ASCII: Windows PowerShell 5.1 lee como ANSI un archivo sin BOM.
param([System.Management.Automation.InvocationInfo]$Invocation = $MyInvocation)

# Pintar stdout solo si nadie puede estar capturando: con -File, la redireccion del proceso se ve en
# IsOutputRedirected; en una sesion, la linea de invocacion no tiene que traer pipe, > ni asignacion.
$script:CanPaintData = (-not [Console]::IsOutputRedirected) -and (
  (-not $Invocation.Line) -or ((-not $Invocation.ScriptName) -and ($Invocation.Line -notmatch '[|>=]'))
)
$script:Escape = [string][char]27
$script:ClearLine = "`r$($script:Escape)[2K"
$script:Reset = "$($script:Escape)[0m"
$script:AnsiEscapePattern = "$([char]27)\[[0-9;?]*[ -/]*[@-~]"
$script:RegionalIndicator = '^\uD83C[\uDDE6-\uDDFF]$'
$script:ColumnGap = '  '
$script:MaximumLayoutColumns = 80 # tablas y recuadros: nunca mas anchos que esto
$script:WideCharacter = '^([\u1100-\u115F\u2E80-\uA4CF\uAC00-\uD7A3\uF900-\uFAFF\uFE30-\uFE6F\uFF00-\uFF60\uFFE0-\uFFE6]|[\uD83C-\uD83E][\uDC00-\uDFFF])'

# El caracter del proyecto vive aca. Reemplazar estos valores: solo muestran la forma.
$script:Theme = @{
  Colors            = @{
    accent  = @{ Rgb = @(94, 196, 182); Ansi256 = 79; Ansi16 = 36 }
    muted   = @{ Rgb = @(138, 147, 166); Ansi256 = 102; Ansi16 = 90 }
    done    = @{ Rgb = @(126, 211, 135); Ansi256 = 114; Ansi16 = 32 }
    skipped = @{ Rgb = @(138, 147, 166); Ansi256 = 102; Ansi16 = 90 }
    changed = @{ Rgb = @(122, 176, 255); Ansi256 = 111; Ansi16 = 34 }
    warning = @{ Rgb = @(240, 196, 96); Ansi256 = 221; Ansi16 = 33 }
    error   = @{ Rgb = @(244, 118, 118); Ansi256 = 210; Ansi16 = 31 }
  }
  Statuses          = @{
    done    = @{ Glyph = [string][char]0x2714; Word = 'hecho' }
    skipped = @{ Glyph = [string][char]0x21B7; Word = 'saltado' }
    changed = @{ Glyph = '~'; Word = 'cambiado' }
    warning = @{ Glyph = '!'; Word = 'aviso' }
    error   = @{ Glyph = [string][char]0x2716; Word = 'error' }
  }
  SpinnerFrames     = @(0x280B, 0x2819, 0x2839, 0x2838, 0x283C, 0x2834, 0x2826, 0x2827, 0x2807, 0x280F) | ForEach-Object { [string][char]$_ }
  SpinnerIntervalMs = 90
  HeartbeatSeconds  = 20
  Gradient          = @{ From = @(94, 196, 182); To = @(122, 176, 255) }
  # Brillo del lanzador: color de la franja, su ancho y su paso en columnas, y el ritmo del ciclo.
  Shimmer           = @{ Highlight = @(236, 246, 255); BandColumns = 7; StepColumns = 2; FrameMs = 40; RestFrames = 12 }
}

# Modo agente (seccion 1): renombrar TOOL_AGENT por herramienta. Valor esperado, o $null si alcanza con no vacia.
$script:AgentOverrideVariable = 'TOOL_AGENT'
$script:AgentEnvironmentSignals = [ordered]@{ AI_AGENT = $null; CLAUDECODE = '1'; CODEX_SESSION_ID = $null; CODEX_THREAD_ID = $null; HERMES_AGENT = 'true' }

function Test-AgentSession {
  $override = ([string][Environment]::GetEnvironmentVariable($script:AgentOverrideVariable)).Trim().ToLowerInvariant()
  if ($override -in @('0', 'false')) { return $false }
  if ($override -in @('1', 'true')) { return $true }
  foreach ($name in $script:AgentEnvironmentSignals.Keys) {
    $value = ([string][Environment]::GetEnvironmentVariable($name)).Trim().ToLowerInvariant()
    $expected = $script:AgentEnvironmentSignals[$name]
    if ($value -and ($null -eq $expected -or $value -eq $expected)) { return $true }
  }
  return $false
}

function Get-ColorDepth {
  param([Parameter(Mandatory)][bool]$IsRedirected)

  if (Test-AgentSession) { return 1 } # aunque haya consola y FORCE_COLOR
  $forceColor = $env:FORCE_COLOR
  if ($env:NO_COLOR -or $env:TERM -eq 'dumb' -or $forceColor -eq '0' -or $forceColor -eq 'false') { return 1 }
  if ($forceColor) {
    $forcedDepths = @{ '1' = 4; '2' = 8; '3' = 24 }
    if ($forcedDepths.ContainsKey($forceColor)) { return $forcedDepths[$forceColor] }
    return 4
  }
  if (($env:CI -and $env:CI -ne '0' -and $env:CI -ne 'false') -or $IsRedirected) { return 1 }
  $virtualTerminalProperty = $Host.UI.PSObject.Properties['SupportsVirtualTerminal']
  if (-not ($virtualTerminalProperty -and $virtualTerminalProperty.Value)) { return 1 }
  if ($env:COLORTERM -match 'truecolor|24bit' -or $env:OS -eq 'Windows_NT') { return 24 }
  if ($env:TERM -match '256') { return 8 }
  return 4
}

function New-ConsoleOutput {
  param([Parameter(Mandatory)][ValidateSet('Data', 'Ui')][string]$Role)

  $isRedirected = [Console]::IsErrorRedirected
  if ($Role -eq 'Data') { $isRedirected = -not $script:CanPaintData }
  $depth = Get-ColorDepth -IsRedirected $isRedirected
  return @{
    Role         = $Role
    IsRedirected = $isRedirected
    IsAgent      = Test-AgentSession
    Depth        = $depth
    CanAnimate   = ($depth -gt 1) -and (-not $isRedirected)
  }
}

function Get-OutputWidth {
  param([Parameter(Mandatory)][hashtable]$Output)

  if ($Output.IsRedirected) { return [int]::MaxValue }
  try { return [Console]::WindowWidth } catch { return 80 }
}

# Ancho de tablas y recuadros: el de la terminal, hasta MaximumLayoutColumns. Sin terminal, ese tope.
function Get-LayoutWidth {
  param([Parameter(Mandatory)][hashtable]$Output)

  return [Math]::Min((Get-OutputWidth -Output $Output), $script:MaximumLayoutColumns)
}

function Write-Ui {
  param([AllowEmptyString()][string]$Text = '', [switch]$NoNewline)

  if ($NoNewline) { [Console]::Error.Write($Text) } else { [Console]::Error.WriteLine($Text) }
}

function Format-Paint {
  param(
    [Parameter(Mandatory)][hashtable]$Output,
    [Parameter(Mandatory)][string]$ColorName,
    [Parameter(Mandatory)][AllowEmptyString()][string]$Text,
    [switch]$Bold
  )

  if ($Output.Depth -le 1) { return $Text }
  $color = $script:Theme.Colors[$ColorName]
  $code = [string]$color.Ansi16
  if ($Output.Depth -eq 24) { $code = "38;2;$($color.Rgb -join ';')" }
  if ($Output.Depth -eq 8) { $code = "38;5;$($color.Ansi256)" }
  $weight = ''
  if ($Bold) { $weight = '1;' }
  return "$($script:Escape)[$weight${code}m$Text$($script:Escape)[0m"
}

function Format-Bold {
  param([Parameter(Mandatory)][hashtable]$Output, [Parameter(Mandatory)][AllowEmptyString()][string]$Text)

  if ($Output.Depth -le 1) { return $Text }
  return "$($script:Escape)[1m$Text$($script:Escape)[0m"
}

# Graphemes con su ancho. Windows PowerShell 5.1 (.NET Framework) separa los dos indicadores regionales
# de una bandera: se vuelven a juntar para que mida 2 celdas, como en PowerShell 7.
function Get-TextElements {
  param([AllowEmptyString()][string]$Text = '')

  $result = New-Object System.Collections.Generic.List[object]
  if (-not $Text) { return , $result.ToArray() }
  $elements = [System.Globalization.StringInfo]::GetTextElementEnumerator($Text)
  $isOpenFlag = $false
  while ($elements.MoveNext()) {
    $element = $elements.GetTextElement()
    $isRegionalIndicator = $element -match $script:RegionalIndicator
    if ($isRegionalIndicator -and $isOpenFlag) {
      $result[$result.Count - 1].Text += $element
      $isOpenFlag = $false
      continue
    }
    $isOpenFlag = $isRegionalIndicator
    $cells = 1
    if ($element -match $script:WideCharacter) { $cells = 2 }
    $result.Add([pscustomobject]@{ Text = $element; Cells = $cells })
  }
  return , $result.ToArray()
}

function Get-VisibleWidth {
  param([AllowEmptyString()][string]$Text = '')

  $usedCells = 0
  foreach ($element in (Get-TextElements ($Text -replace $script:AnsiEscapePattern, ''))) { $usedCells += $element.Cells }
  return $usedCells
}

# Prefijo que entra en $Width celdas. Siempre lleva un grapheme, para que el ajuste avance.
# Los escapes de color miden 0 y se copian enteros; si se corto un texto pintado, cierra el color.
function Get-FittingPrefix {
  param([AllowEmptyString()][string]$Text = '', [int]$Width)

  if (-not $Text) { return '' }
  $usedCells = 0
  $prefix = ''
  $hasEscapes = $false
  $wasCut = $false
  foreach ($part in [regex]::Split($Text, "($($script:AnsiEscapePattern))")) {
    if ($part -match "^$($script:AnsiEscapePattern)$") {
      if (-not $wasCut) { $prefix += $part }
      $hasEscapes = $true
      continue
    }
    if ($wasCut -or -not $part) { continue }
    foreach ($element in (Get-TextElements $part)) {
      if ($usedCells -gt 0 -and $usedCells + $element.Cells -gt $Width) { $wasCut = $true; break }
      $usedCells += $element.Cells
      $prefix += $element.Text
    }
  }
  if ($wasCut -and $hasEscapes) { return "$prefix$($script:Reset)" }
  return $prefix
}

function Format-Pad {
  param([AllowEmptyString()][string]$Text = '', [int]$Width, [switch]$AlignRight)

  $padding = ' ' * [Math]::Max($Width - (Get-VisibleWidth $Text), 0)
  if ($AlignRight) { return "$padding$Text" }
  return "$Text$padding"
}

function Split-TextToWidth {
  param([AllowEmptyString()][string]$Text = '', [int]$Width)

  $lines = New-Object System.Collections.Generic.List[string]
  $line = ''
  foreach ($word in ($Text -split ' ')) {
    $candidate = $word
    if ($line) { $candidate = "$line $word" }
    if ((Get-VisibleWidth $candidate) -le $Width) {
      $line = $candidate
      continue
    }
    if ($line) { $lines.Add($line) }
    $line = $word
    # Una palabra mas ancha que la linea (URL, mail, ID) va sola y entera: partirla rompe el clic y el copiado.
    if ((Get-VisibleWidth $word) -gt $Width) {
      $lines.Add($word)
      $line = ''
    }
  }
  if ($line -or $lines.Count -eq 0) { $lines.Add($line) }
  return , $lines.ToArray()
}

function Get-StatusLabel {
  param([Parameter(Mandatory)][string]$StatusName)

  $status = $script:Theme.Statuses[$StatusName]
  return "$($status.Glyph) $($status.Word)"
}

# Cada columna: @{ Title; Read = { param($row) ... }; ColorOf = { param($row) ... }; AlignRight = $true }.
function Get-RenderedTable {
  param([Parameter(Mandatory)][hashtable]$Output, [Parameter(Mandatory)][object[]]$Columns, [Parameter(Mandatory)][object[]]$Rows)

  $columnWidths = @()
  foreach ($column in $Columns) {
    $widest = Get-VisibleWidth $column.Title
    foreach ($row in $Rows) { $widest = [Math]::Max($widest, (Get-VisibleWidth ([string](& $column.Read $row)))) }
    $columnWidths += $widest
  }
  $tableWidth = ($columnWidths | Measure-Object -Sum).Sum + $script:ColumnGap.Length * ($Columns.Count - 1)
  $outputWidth = Get-LayoutWidth -Output $Output

  $lines = New-Object System.Collections.Generic.List[string]
  if ($tableWidth -gt $outputWidth) {
    # Cada fila es un bloque (el nombre y, debajo, un campo por linea) y una linea divisoria la separa de la siguiente.
    $divider = Format-Paint -Output $Output -ColorName muted -Text ([string][char]0x2500 * $outputWidth)
    for ($rowIndex = 0; $rowIndex -lt $Rows.Count; $rowIndex++) {
      $row = $Rows[$rowIndex]
      if ($rowIndex -gt 0) { $lines.Add($divider) }
      foreach ($line in (Split-TextToWidth -Text ([string](& $Columns[0].Read $row)) -Width $outputWidth)) { $lines.Add((Format-Bold -Output $Output -Text $line)) }
      foreach ($column in ($Columns | Select-Object -Skip 1)) {
        # Dos columnas mas angosto y con la sangria en cada linea: Split-TextToWidth no conserva espacios al inicio.
        # Un dato que no entra ni partido (URL, ID) va sin sangria, para no pasarse del ancho y partirse.
        $fieldWidth = [Math]::Max($outputWidth - 2, 1)
        foreach ($fieldLine in (Split-TextToWidth -Text "$($column.Title): $(& $column.Read $row)" -Width $fieldWidth)) {
          $line = if ((Get-VisibleWidth $fieldLine) -gt $fieldWidth) { $fieldLine } else { "  $fieldLine" }
          if ($column.ColorOf) { $line = Format-Paint -Output $Output -ColorName (& $column.ColorOf $row) -Text $line }
          $lines.Add($line)
        }
      }
    }
    return , $lines.ToArray()
  }

  $headerCells = for ($i = 0; $i -lt $Columns.Count; $i++) {
    Format-Bold -Output $Output -Text (Format-Pad -Text $Columns[$i].Title -Width $columnWidths[$i] -AlignRight:([bool]$Columns[$i].AlignRight))
  }
  $lines.Add(($headerCells -join $script:ColumnGap).TrimEnd(' '))
  foreach ($row in $Rows) {
    $cells = for ($i = 0; $i -lt $Columns.Count; $i++) {
      $cell = Format-Pad -Text ([string](& $Columns[$i].Read $row)) -Width $columnWidths[$i] -AlignRight:([bool]$Columns[$i].AlignRight)
      if ($Columns[$i].ColorOf) { $cell = Format-Paint -Output $Output -ColorName (& $Columns[$i].ColorOf $row) -Text $cell }
      $cell
    }
    $lines.Add(($cells -join $script:ColumnGap).TrimEnd(' '))
  }
  return , $lines.ToArray()
}

# Recuadro con titulo, para el resumen y los avisos largos.
function Write-Box {
  param(
    [Parameter(Mandatory)][hashtable]$Output,
    [Parameter(Mandatory)][string]$Title,
    [Parameter(Mandatory)][AllowEmptyCollection()][string[]]$Lines
  )

  $widest = Get-VisibleWidth $Title
  foreach ($line in $Lines) { $widest = [Math]::Max($widest, (Get-VisibleWidth $line)) }
  $innerWidth = [Math]::Min($widest, [Math]::Max((Get-LayoutWidth -Output $Output) - 4, 1))
  $horizontal = ([string][char]0x2500) * ($innerWidth + 2)
  $side = Format-Paint -Output $Output -ColorName accent -Text ([string][char]0x2502)
  Write-Ui (Format-Paint -Output $Output -ColorName accent -Text "$([char]0x256D)$horizontal$([char]0x256E)")
  foreach ($line in (Split-TextToWidth -Text $Title -Width $innerWidth)) {
    # El titulo no es un dato que se copia: una palabra mas ancha que el recuadro se recorta.
    if ((Get-VisibleWidth $line) -gt $innerWidth) { $line = "$(Get-FittingPrefix -Text $line -Width ([Math]::Max($innerWidth - 1, 1)))$([char]0x2026)" }
    Write-Ui "$side $(Format-Paint -Output $Output -ColorName accent -Bold -Text (Format-Pad -Text $line -Width $innerWidth)) $side"
  }
  foreach ($sourceLine in $Lines) {
    foreach ($line in (Split-TextToWidth -Text $sourceLine -Width $innerWidth)) {
      # Un dato mas ancho que el recuadro va entero y sin borde.
      if ((Get-VisibleWidth $line) -gt $innerWidth) { Write-Ui $line; continue }
      Write-Ui "$side $(Format-Pad -Text $line -Width $innerWidth) $side"
    }
  }
  Write-Ui (Format-Paint -Output $Output -ColorName accent -Text "$([char]0x2570)$horizontal$([char]0x256F)")
}

# Letras de bloque del lanzador: 2 filas del mismo ancho por caracter, sin distinguir mayusculas. En codigo
# ASCII para que el kit lo siga siendo: T es la mitad de arriba, B la de abajo y F el bloque lleno.
$script:WordmarkFont = @{
  a = 'BTF', 'FTF'; b = 'FBB', 'FBF'; c = 'FTT', 'FBB'; d = 'FTB', 'FBT'; e = 'FTT', 'FFB'; f = 'FTT', 'FT '
  g = 'FTT', 'FBF'; h = 'F F', 'FTF'; i = 'F', 'F'; j = '  F', 'FBF'; k = 'FBT', 'F F'; l = 'F  ', 'FBB'
  m = 'FTBTF', 'F T F'; n = 'FB F', 'F TF'; o = 'FTF', 'FBF'; p = 'FTF', 'FTT'; q = 'FTF', 'TTF'; r = 'FTF', 'FTB'
  s = 'FT', 'BF'; t = 'TFT', ' F '; u = 'F F', 'FBF'; v = 'F F', 'TBT'; w = 'F F F', 'TBTBT'; x = 'TBT', 'F F'
  y = 'FBF', ' F '; z = 'TF', 'FB'; '0' = 'FTF', 'FBF'; '1' = 'BF', ' F'; '2' = 'TF', 'FB'; '3' = 'TTF', 'BFF'
  '4' = 'F F', 'TTF'; '5' = 'FT', 'BF'; '6' = 'FBB', 'FBF'; '7' = 'TTF', '  F'; '8' = 'FFF', 'FBF'; '9' = 'FTF', 'TTF'
  '-' = 'BB', '  '; '_' = '  ', 'BB'; '.' = ' ', 'B'; ' ' = '  ', '  '
}

# Las 2 filas del wordmark, o $null si algun caracter no esta en la fuente.
function Get-WordmarkRows {
  param([Parameter(Mandatory)][string]$Name)

  $codes = @('', '')
  foreach ($character in $Name.ToCharArray()) {
    $glyph = $script:WordmarkFont[[string]$character]
    if (-not $glyph) { return $null }
    for ($row = 0; $row -lt 2; $row++) {
      if ($codes[$row].Length -gt 0) { $codes[$row] += ' ' }
      $codes[$row] += $glyph[$row]
    }
  }
  if (-not $codes[0]) { return $null }
  $blocks = $codes | ForEach-Object { $_.Replace('T', [string][char]0x2580).Replace('B', [string][char]0x2584).Replace('F', [string][char]0x2588) }
  return , @($blocks)
}

# Degradado en diagonal; con -BandCenter, la franja del brillo aclara las celdas cercanas a esa diagonal.
function Format-Wordmark {
  param([Parameter(Mandatory)][hashtable]$Output, [Parameter(Mandatory)][string[]]$Rows, [int]$BandCenter = [int]::MinValue)

  if ($Output.Depth -lt 24) { return , @($Rows | ForEach-Object { Format-Paint -Output $Output -ColorName accent -Bold -Text $_ }) }
  $from = $script:Theme.Gradient.From
  $to = $script:Theme.Gradient.To
  $shimmer = $script:Theme.Shimmer
  $lastDiagonal = [Math]::Max($Rows[0].Length - 1 + 2 * ($Rows.Count - 1), 1)
  $painted = New-Object System.Collections.Generic.List[string]
  for ($rowIndex = 0; $rowIndex -lt $Rows.Count; $rowIndex++) {
    $builder = New-Object System.Text.StringBuilder
    $row = $Rows[$rowIndex]
    for ($column = 0; $column -lt $row.Length; $column++) {
      $cell = $row[$column]
      if ($cell -eq ' ') { [void]$builder.Append(' '); continue }
      $diagonal = $column + 2 * $rowIndex # la fila de abajo va corrida: el degradado y el brillo caen en diagonal
      $closeness = 0.0
      if ($BandCenter -ne [int]::MinValue) { $closeness = [Math]::Max(0.0, 1.0 - [Math]::Abs($diagonal - $BandCenter) / $shimmer.BandColumns) }
      $channels = for ($channel = 0; $channel -lt 3; $channel++) {
        $base = $from[$channel] + ($to[$channel] - $from[$channel]) * $diagonal / $lastDiagonal
        [int][Math]::Round($base + ($shimmer.Highlight[$channel] - $base) * $closeness * $closeness)
      }
      [void]$builder.Append("$($script:Escape)[38;2;$($channels -join ';')m$cell")
    }
    $painted.Add("$($builder.ToString())$($script:Reset)")
  }
  return , $painted.ToArray()
}

# Lanzador: el nombre como wordmark de 2 filas y, debajo, la version y que hace. Lo escribe y devuelve
# @{ Wordmark; Lines } para el brillo (Wordmark es $null si bajo a una linea o no hay color).
function Write-Launcher {
  param(
    [Parameter(Mandatory)][hashtable]$Output,
    [Parameter(Mandatory)][string]$Name,
    [Parameter(Mandatory)][string]$Version,
    [Parameter(Mandatory)][string]$Description
  )

  $versionLabel = "v$Version"
  $layoutWidth = Get-LayoutWidth -Output $Output
  $lines = New-Object System.Collections.Generic.List[string]
  $rows = $null
  if ($Output.Depth -gt 1) { $rows = Get-WordmarkRows -Name $Name }
  if ($Output.Depth -le 1) {
    $lines.Add("$Name $versionLabel")
    foreach ($line in (Split-TextToWidth -Text $Description -Width $layoutWidth)) { $lines.Add($line) }
  } elseif (-not $rows -or $rows[0].Length -gt $layoutWidth) {
    $rows = $null
    $lines.Add("$(Format-Paint -Output $Output -ColorName accent -Bold -Text $Name) $(Format-Paint -Output $Output -ColorName muted -Text $versionLabel)")
    foreach ($line in (Split-TextToWidth -Text $Description -Width $layoutWidth)) { $lines.Add((Format-Paint -Output $Output -ColorName muted -Text $line)) }
  } else {
    foreach ($line in (Format-Wordmark -Output $Output -Rows $rows)) { $lines.Add($line) }
    # La descripcion sigue a la version; si se parte, sus renglones quedan alineados debajo de su primera palabra.
    $prefixWidth = $versionLabel.Length + 3
    $prefix = "$(Format-Paint -Output $Output -ColorName accent -Bold -Text $versionLabel) $(Format-Paint -Output $Output -ColorName muted -Text ([string][char]0x00B7)) "
    foreach ($line in (Split-TextToWidth -Text $Description -Width ([Math]::Max($layoutWidth - $prefixWidth, 1)))) {
      $lines.Add("$prefix$(Format-Paint -Output $Output -ColorName muted -Text $line)")
      $prefix = ' ' * $prefixWidth
    }
  }
  foreach ($line in $lines) { Write-Ui $line }
  return @{ Wordmark = $rows; Lines = $lines.ToArray() }
}

# Espera hasta que $IsFinished devuelva verdadero, con el brillo sobre el lanzador recien escrito, que tiene que
# ser lo ultimo en la consola: el brillo sube el cursor para redibujar. Sin 24 bits o sin animacion, solo espera.
# Cada cuadro se calcula la primera vez que hace falta, asi un trabajo corto no paga los del ciclo entero.
function Wait-WithLauncherShimmer {
  param([Parameter(Mandatory)][hashtable]$Output, [Parameter(Mandatory)][hashtable]$Launcher, [Parameter(Mandatory)][scriptblock]$IsFinished)

  $shimmer = $script:Theme.Shimmer
  if (-not $Launcher.Wordmark -or -not $Output.CanAnimate -or $Output.Depth -lt 24) {
    while (-not (& $IsFinished)) { Start-Sleep -Milliseconds $shimmer.FrameMs }
    return
  }
  if (& $IsFinished) { return }
  $rows = $Launcher.Wordmark
  $lastDiagonal = $rows[0].Length - 1 + 2 * ($rows.Count - 1)
  $bandCenters = New-Object System.Collections.Generic.List[int]
  for ($center = -$shimmer.BandColumns; $center -le $lastDiagonal + $shimmer.BandColumns; $center += $shimmer.StepColumns) { $bandCenters.Add($center) }
  $frameCount = $bandCenters.Count + $shimmer.RestFrames
  $frames = @{}
  $linesAbove = $Launcher.Lines.Count # el cursor esta en el renglon siguiente a la ultima linea
  $linesBelowWordmark = $linesAbove - $rows.Count + 1
  $drawFrame = {
    param([string[]]$PaintedRows)
    $body = ($PaintedRows | ForEach-Object { "$($script:Escape)[2K$_" }) -join "`r`n"
    Write-Ui "$($script:Escape)[${linesAbove}A`r$body`r$($script:Escape)[${linesBelowWordmark}B" -NoNewline
  }
  $widestLine = ($Launcher.Lines | ForEach-Object { Get-VisibleWidth -Text $_ } | Measure-Object -Maximum).Maximum
  # Con menos filas, el wordmark ya salio por arriba: ESC[nA se frena en el borde y redibujaria un renglon mas
  # abajo, pisando la linea de meta. Una linea mas ancha que la consola (una URL larga en la descripcion) ocupa
  # dos renglones y corre el redibujo igual. Se mide en cada cuadro, porque la consola puede achicarse en medio.
  $fitsOnScreen = { try { [Console]::WindowHeight -gt $linesAbove -and [Console]::WindowWidth -ge $widestLine } catch { $false } }
  if (-not (& $fitsOnScreen)) {
    while (-not (& $IsFinished)) { Start-Sleep -Milliseconds $shimmer.FrameMs }
    return
  }
  $frameIndex = 0
  Write-Ui "$($script:Escape)[?25l" -NoNewline
  try {
    while (-not (& $IsFinished)) {
      if (& $fitsOnScreen) {
        $slot = $frameIndex % $frameCount
        if (-not $frames.ContainsKey($slot)) {
          if ($slot -lt $bandCenters.Count) { $frames[$slot] = Format-Wordmark -Output $Output -Rows $rows -BandCenter $bandCenters[$slot] }
          else { $frames[$slot] = Format-Wordmark -Output $Output -Rows $rows }
        }
        & $drawFrame $frames[$slot]
        $frameIndex++
      }
      Start-Sleep -Milliseconds $shimmer.FrameMs
    }
  } finally {
    if ($frameIndex -gt 0 -and (& $fitsOnScreen)) { & $drawFrame (Format-Wordmark -Output $Output -Rows $rows) } # se asienta en el degradado
    Write-Ui "$($script:Escape)[?25h" -NoNewline
  }
}

function Restore-Console {
  if ($script:UiOutput -and $script:UiOutput.CanAnimate) { Write-Ui "$($script:ClearLine)$($script:Escape)[?25h" -NoNewline }
}

# Espera hasta que $IsFinished devuelva verdadero: la pausa solo existe mientras hay trabajo.
function Wait-WithSpinner {
  param([Parameter(Mandatory)][hashtable]$Output, [Parameter(Mandatory)][string]$Label, [Parameter(Mandatory)][scriptblock]$IsFinished)

  $stopwatch = [System.Diagnostics.Stopwatch]::StartNew()
  if (-not $Output.CanAnimate) {
    Write-Ui "... $Label"
    $nextHeartbeatSeconds = $script:Theme.HeartbeatSeconds
    while (-not (& $IsFinished)) {
      Start-Sleep -Milliseconds $script:Theme.SpinnerIntervalMs
      if ($stopwatch.Elapsed.TotalSeconds -ge $nextHeartbeatSeconds) {
        Write-Ui ("... {0} ({1:mm\:ss})" -f $Label, $stopwatch.Elapsed)
        $nextHeartbeatSeconds += $script:Theme.HeartbeatSeconds
      }
    }
    return $stopwatch.Elapsed
  }

  $frameIndex = 0
  Write-Ui "$($script:Escape)[?25l" -NoNewline
  try {
    while (-not (& $IsFinished)) {
      $frame = $script:Theme.SpinnerFrames[$frameIndex % $script:Theme.SpinnerFrames.Count]
      $frameIndex++
      $text = "{0} {1:mm\:ss}" -f $Label, $stopwatch.Elapsed
      $maximumWidth = [Math]::Max((Get-OutputWidth -Output $Output) - 3, 1)
      $text = Get-FittingPrefix -Text $text -Width $maximumWidth
      Write-Ui "$($script:ClearLine)$(Format-Paint -Output $Output -ColorName accent -Text $frame) $text" -NoNewline
      Start-Sleep -Milliseconds $script:Theme.SpinnerIntervalMs
    }
  } finally {
    Restore-Console
  }
  return $stopwatch.Elapsed
}

# Entrada: envolver el trabajo para restaurar la consola en toda salida.
function Invoke-WithConsole {
  param([Parameter(Mandatory)][scriptblock]$Body)

  $originalEncoding = [Console]::OutputEncoding
  try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { $originalEncoding = $null }
  $script:DataOutput = New-ConsoleOutput -Role Data
  $script:UiOutput = New-ConsoleOutput -Role Ui
  $exitCode = 130
  try {
    & $Body
    $exitCode = 0
  } catch {
    Restore-Console
    Write-Ui (Format-Paint -Output $script:UiOutput -ColorName error -Text "$([char]0x2716) error: $($_.Exception.Message)")
    $exitCode = 1
  } finally {
    # Corre tambien con Ctrl+C. No usar [Environment]::Exit: cerraria la sesion de quien lo lanzo.
    Restore-Console
    if ($originalEncoding) { try { [Console]::OutputEncoding = $originalEncoding } catch { } }
  }
  exit $exitCode
}
