"""El linter estático en bash, zsh y PowerShell: cada regla con un script que la rompe y su versión corregida."""

from pathlib import Path
import tempfile
import unittest

import test_lint

FLAGS = 'case "$1" in\n  --path) target=$2 ;;\nesac\n'
CASES = {
    "LINT003": [
        ("a.sh", "echo \"✓ $name publicado\"", "echo \"✓ $name publicado\" >&2\necho \"$name: $total\"\nmessage=$(echo '✓ listo')\necho '✓ listo' > \"$report\""),
        ("a.sh", "printf '\\033[32m✔\\033[0m %s\\n' \"$name\"", "show() {\n  printf '✔ %s\\n' \"$1\"\n} >&2\nshow api"),
        ("a.ps1", "Write-Host 'Publicando…'", "[Console]::Error.WriteLine('Publicando…')\nWrite-Output $total\nWrite-Output 'Usá Write-Host con cuidado'")],
    "LINT004": [("a.sh", "echo \"reintento $attempt de 5\" >&2", "echo \"reintento $attempt de $MAXIMUM\" >&2  # intento 2 de 5")],
    "LINT005": [
        ("a.sh", FLAGS + 'rm -rf "$target"', FLAGS.replace("esac", "  --force) force=1 ;;\nesac") + 'rm -rf "$target"'),
        ("a.sh", FLAGS + 'rm -rf "$target"', FLAGS + 'work=$(mktemp -d)\nrm -rf "$work"\nrm "$target.lock"'),
        ("a.ps1", "param(\n  [string]$Path\n)\nRemove-Item -Recurse $Path", "param(\n  [string]$Path,\n  [switch]$Force\n)\nRemove-Item -Recurse $Path"),
        ("a.ps1", "param(\n  [string]$Path\n)\nRemove-Item -Recurse $Path", "[CmdletBinding(SupportsShouldProcess)]\nparam(\n  [string]$Path\n)\nRemove-Item -Recurse $Path")],
    "LINT006": [
        ("a.sh", "read -rp 'Nombre: ' name", "case \"$1\" in\n  --name) name=$2 ;;\nesac\nread -rp 'Nombre: ' name\nwhile read -r line; do :; done < list"),
        ("a.ps1", "$name = Read-Host 'Nombre'", "param(\n  [string]$Name\n)\nif (-not $Name) { $Name = Read-Host 'Nombre' }")],
    "LINT008": [
        ("a.sh", "body=$(curl -fsS \"$address\")", "body=$(curl -fsS --max-time 10 \"$address\")\ncurl -sSm 10 \"$address\"\ncurl \"${options[@]}\" \"$address\"\ncommand -v curl"),
        ("a.zsh", "curl -fsS \\\n  \"$address\"", "curl -fsS \\\n  --max-time 10 \"$address\""),
        ("a.ps1", "$body = Invoke-RestMethod $address", "$body = Invoke-RestMethod $address -TimeoutSec 10\nInvoke-WebRequest @options")],
    "LINT009": [
        ("a.sh", "if [ -n \"$CI\" ]; then plain=1; fi", "case \"${CI:-}\" in '' | 0 | false) ;; *) plain=1 ;; esac\n[ -z \"${NO_COLOR:-}\" ] && color=1"),
        ("a.sh", "[[ -n ${FORCE_COLOR:-} ]] && color=1", "[[ -n ${FORCE_COLOR:-} && $FORCE_COLOR != 0 ]] && color=1"),
        ("a.sh", "columns=$(tput cols 2>/dev/null)", "columns=$(stty size 2>/dev/null </dev/tty)"),
        ("a.sh", "is_plain() {\n  [ -t 1 ] || echo 1\n}\nplain=$(is_plain)", "[ -t 1 ] || plain=1"),
        ("a.ps1", "if ($env:CI) { $plain = $true }", "if ($env:CI -notin $null, '', '0', 'false') { $plain = $true }\nif ($env:NO_COLOR) { $plain = $true }")],
    "LINT013": [
        ("a.sh", "printf '\\033[?25l' >&2", "trap 'printf \"\\033[?25h\" >&2' EXIT\nprintf '\\033[?25l' >&2"),
        ("a.ps1", "[Console]::CursorVisible = $false", "try { [Console]::CursorVisible = $false } finally { [Console]::CursorVisible = $true }")],
    "LINT014": [("a.sh", "--name) :;;\nname=$(gum input --placeholder nombre)\nrun \"$name\"",
                 "--name) :;;\nname=$(gum input --placeholder nombre) || exit 130\nrun \"$name\"")],
    "LINT015": [
        ("a.sh", "curl --max-time 9 -H \"Authorization: Bearer $TOKEN\" \"$address\"", "curl --max-time 9 -H @\"$header_file\" -H \"Accept: application/json\" \"$address\""),
        ("a.sh", "curl --max-time 9 -u \"$user:$password\" \"$address\"", "curl --max-time 9 --config - \"$address\" < \"$secrets\"")],
}


class ShellLintTest(unittest.TestCase):
    lint = test_lint.LintTest.lint

    def test_each_rule_rejects_the_fault_and_accepts_the_fix(self):
        for rule, samples in CASES.items():
            for name, faulty, fixed in samples:
                with self.subTest(rule=rule, file=name, source=faulty):
                    self.assertEqual({found for found, _ in self.lint(name, faulty)}, {rule})
                    self.assertEqual(self.lint(name, fixed), [])

    def test_comments_and_embedded_documents_are_not_commands(self):
        self.assertEqual(self.lint("a.sh", "# curl x\ncat <<EOF\ncurl x\necho '✓ listo'\nEOF\necho '✓ listo'"), [("LINT003", 6)])
        self.assertEqual(self.lint("a.ps1", "<#\nWrite-Host 'x'\n#>\n$text = @'\nWrite-Host 'x'\n'@\nWrite-Host 'x'"), [("LINT003", 7)])
        self.assertEqual(self.lint("a.sh", "# cli-lint: permitir LINT008 el servidor corta solo\ncurl \"$address\""), [])

    def test_naming_a_command_in_a_text_does_not_run_it(self):
        for name, source in (("a.ps1", "Write-Output 'Use Invoke-RestMethod to fetch data.'"), ("a.ps1", '$help = "Usá iwr o Read-Host; Remove-Item -Recurse borra todo"'),
                             ("a.sh", "help='Probá: x; curl https://example.com; rm -rf build; read -p nombre'"),
                             ("a.ps1", 'Write-Output "Hoy: $(Get-Date). Usá Write-Host, iwr o Read-Host."'), ("a.ps1", '$ready -and "Usá Write-Host"'),
                             ("a.sh", 'help="Hoy: $(date "+%F"); curl https://example.com"')):
            with self.subTest(source=source):
                self.assertEqual(self.lint(name, source), [])
        # Lo que va dentro de `$(…)` o después de `&` sí se ejecuta, y un límite nombrado en un texto no limita nada.
        for name, source in (("a.ps1", 'Write-Output "Estado: $(Invoke-RestMethod $address)"'), ("a.sh", 'echo "estado: $(curl "$address")"'),
                             ("a.ps1", '& "Invoke-RestMethod" $address'), ("a.ps1", "$body = & 'iwr' $address"), ("a.ps1", '"$(& "irm" $address) listo"'),
                             ("a.ps1", "$body = Invoke-RestMethod $address -Body 'usá -TimeoutSec 5'")):
            with self.subTest(source=source):
                self.assertEqual(self.lint(name, source), [("LINT008", 1)])
        self.assertEqual(self.lint("a.ps1", "$name = & 'Read-Host' 'Nombre'"), [("LINT006", 1)])

    def test_reads_a_launcher_without_extension_by_its_first_line(self):
        for first_line, body, rule in (("#!/usr/bin/env bash", "echo '✓ listo'", "LINT003"), ("#!/usr/bin/env python3", "print('✓ listo')", "LINT003"),
                                       ("#!/usr/bin/env node", "console.log('✓ listo');", "LINT003")):
            with self.subTest(first_line=first_line):
                self.assertEqual(self.lint("herramienta", f"{first_line}\n{body}"), [(rule, 2)])

    def test_the_shell_kits_comply(self):
        kits = Path(__file__).resolve().parents[6] / "golfo-engineering/skills/vivid-visual-output/scripts/terminal"
        status, report, error = test_lint.run_tool("lint.py", kits / "kit.sh", kits / "kit.ps1")
        self.assertEqual((status, report["unchecked"]), (0, []), report or error)


if __name__ == "__main__":
    unittest.main()
