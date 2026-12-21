$ErrorActionPreference = "Stop"

Add-Type -AssemblyName System.Speech

$outputDirectory = Join-Path $PSScriptRoot "audio"
New-Item -ItemType Directory -Force -Path $outputDirectory | Out-Null
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(
    16000,
    [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
    [System.Speech.AudioFormat.AudioChannel]::Mono
)
$samples = @(
    @{ Name = "availability"; Text = "Are there any available appointments this Thursday afternoon?" },
    @{ Name = "specific_time"; Text = "Please book Tuesday at two thirty for a thirty minute appointment." },
    @{ Name = "correction"; Text = "I said Friday morning, not Thursday morning." },
    @{ Name = "confirmation_safety"; Text = "Do not book anything until I confirm the exact time." },
    @{ Name = "reschedule"; Text = "Can we move my appointment to Monday at nine o'clock?" }
)

$synthesizer = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    foreach ($sample in $samples) {
        $path = Join-Path $outputDirectory "$($sample.Name).wav"
        $synthesizer.SetOutputToWaveFile($path, $format)
        $synthesizer.Speak($sample.Text)
        $synthesizer.SetOutputToNull()
    }
} finally {
    $synthesizer.Dispose()
}

Write-Output "Generated $($samples.Count) labeled 16 kHz mono PCM clips in $outputDirectory"
