# Backbone .NET SDK — release candidate

Reference Backbone.Voice.csproj from any .NET 8 or WinForms application.
The SDK uses the shared runtime, not a separate model.

```csharp
using CVNSS.Backbone;
using var voice = new VoiceClient(Environment.GetEnvironmentVariable("BACKBONE_WEB_TOKEN")!);
await voice.ReadyAsync();
File.WriteAllBytes("voice.wav", await voice.SynthesizeAsync("Xin chào Việt Nam!", "Hải Đăng"));
```

Use SubmitAsync, JobStatusAsync, JobAudioAsync and CancelAsync for longer text.
Do not embed secrets in source code. No NuGet publication is implied; CI builds
the project from source. C/C++ and Rust tensor ABI remain version 2.
