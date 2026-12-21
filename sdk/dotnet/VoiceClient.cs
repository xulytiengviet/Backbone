using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace CVNSS.Backbone;
/// <summary>HTTP client only. Shares the installed runtime; does not load model weights.</summary>
public sealed class VoiceClient : IDisposable
{
    private readonly HttpClient client;
    public VoiceClient(string token, string endpoint = "http://127.0.0.1:8765")
    {
        var uri = new Uri(endpoint.TrimEnd('/') + "/");
        if ((uri.Scheme != "https" && !(uri.Scheme == "http" && uri.IsLoopback))
            || uri.UserInfo.Length != 0 || uri.Query.Length != 0 || uri.Fragment.Length != 0)
            throw new ArgumentException("Use HTTPS or HTTP loopback.");
        if (!Regex.IsMatch(token, @"\A[A-Za-z0-9._~-]{1,256}\z"))
            throw new ArgumentException("Invalid token.");
        client = new HttpClient(new HttpClientHandler { AllowAutoRedirect = false, UseProxy = false })
            { BaseAddress = uri, Timeout = TimeSpan.FromMinutes(3) };
        client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);
    }
    private async Task<JsonElement> Json(HttpMethod method, string path, object? body, CancellationToken ct)
    {
        using var req = new HttpRequestMessage(method, path);
        if (body != null) req.Content = JsonContent.Create(body);
        using var response = await client.SendAsync(req, ct);
        response.EnsureSuccessStatusCode();
        return await response.Content.ReadFromJsonAsync<JsonElement>(cancellationToken: ct);
    }
    private static string Job(string id) => Regex.IsMatch(id, @"\A[A-Za-z0-9_-]{24}\z")
        ? "v1/jobs/" + id : throw new ArgumentException("Invalid job ID.");
    private static object Body(string text, string? voice) => voice is null
        ? (object)new { text } : new { text, voice };
    public async Task<JsonElement> ReadyAsync(CancellationToken ct = default)
    {
        var status = await Json(HttpMethod.Get,"v1/status",null,ct);
        if (status.GetProperty("api_version").GetInt32()!=1 || !status.GetProperty("ready").GetBoolean())
            throw new InvalidOperationException("Incompatible runtime.");
        return status;
    }
    public Task<JsonElement> VoicesAsync(CancellationToken ct = default) => Json(HttpMethod.Get,"v1/voices",null,ct);
    public Task<JsonElement> CapabilitiesAsync(CancellationToken ct = default) => Json(HttpMethod.Get,"v1/capabilities",null,ct);
    public Task<JsonElement> ModelsAsync(CancellationToken ct = default) => Json(HttpMethod.Get,"v1/models",null,ct);
    public Task<JsonElement> SubmitAsync(string text,string? voice=null,CancellationToken ct=default) => Json(HttpMethod.Post,"v1/jobs",Body(text,voice),ct);
    public Task<JsonElement> JobStatusAsync(string id,CancellationToken ct=default) => Json(HttpMethod.Get,Job(id),null,ct);
    public Task<JsonElement> CancelAsync(string id,CancellationToken ct=default) => Json(HttpMethod.Delete,Job(id),null,ct);
    private async Task<byte[]> Audio(HttpMethod method,string path,object? body,CancellationToken ct)
    {
        using var req=new HttpRequestMessage(method,path);
        if (body!=null) req.Content=JsonContent.Create(body);
        using var response=await client.SendAsync(req,HttpCompletionOption.ResponseHeadersRead,ct);
        response.EnsureSuccessStatusCode();
        if (response.Content.Headers.ContentType?.MediaType!="audio/wav") throw new InvalidDataException("Expected WAV.");
        using var stream=await response.Content.ReadAsStreamAsync(ct);
        using var output=new MemoryStream();
        var buf=new byte[8192];int n;
        while ((n=await stream.ReadAsync(buf,ct))>0) {
            if (output.Length+n>32*1024*1024+100) throw new InvalidDataException("Audio too large.");
            output.Write(buf,0,n);
        }
        var data=output.ToArray();
        if (data.Length<44 || System.Text.Encoding.ASCII.GetString(data,0,4)!="RIFF" ||
            System.Text.Encoding.ASCII.GetString(data,8,4)!="WAVE") throw new InvalidDataException("Invalid WAV.");
        return data;
    }
    public Task<byte[]> SynthesizeAsync(string text,string? voice=null,CancellationToken ct=default) => Audio(HttpMethod.Post,"v1/tts",Body(text,voice),ct);
    public Task<byte[]> JobAudioAsync(string id,CancellationToken ct=default) => Audio(HttpMethod.Get,Job(id)+"/audio",null,ct);
    public void Dispose()=>client.Dispose();
}
