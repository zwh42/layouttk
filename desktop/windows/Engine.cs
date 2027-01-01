using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.Json;

namespace Layouttk;

internal sealed record Document(double DbuNm, string[] TopCells, Cell[] Cells, Layer[] Layers, uint? DbuPm, bool ReadOnly = false);
internal sealed record LayerCount(uint Number, uint Datatype, long Shapes, long Texts);
internal sealed record LayerScan(string Stamp, double DbuNm, int Cells, LayerCount[] Layers);
internal sealed record PolygonInfo(string Cell, int Element, uint[] Layer, long[][] Points,
    bool Referenced, bool Repeated, int Properties)
{
    public bool Shared => Referenced || Repeated;
    public object Replace(long[][] points) =>
        new { action = "replace", Cell, Element, Layer, expected = Points, points };
    public object Delete() => new { action = "delete", Cell, Element, Layer, expected = Points };
}
internal sealed record EditReport(double DbuNm, Cell[] Cells, Layer[] Layers, string FocusCell,
    int? FocusElement, long Revision, bool Modified, bool CanUndo, bool CanRedo, string[] TopCells,
    JsonElement? FocusOccurrence, JsonElement? Instance);
internal sealed record Cell(string Name, long[]? Bounds, string[] Dependencies);
internal sealed record LayerView(Layer[] Layers, int Matched, int Unused);
internal sealed record Layer(uint Number, uint Datatype, string? Name, string? Color = null, bool Visible = true)
{
    public override string ToString() => $"{Number}/{Datatype}";
}

// Keep numeric pair queries exact in both the 2D sidebar and the 3D inspector.
internal sealed class LayerFilter
{
    private readonly HashSet<string> pairs = [];
    private readonly List<string> names = [];
    public bool Active => pairs.Count + names.Count > 0;

    public LayerFilter(string query)
    {
        foreach (string word in query.Replace(',', ' ').Replace('，', ' ')
                     .Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries))
        {
            if (word.All(c => char.IsAsciiDigit(c) || c == '/')) pairs.Add(word);
            else names.Add(word);
        }
    }

    public bool Matches(uint number, uint datatype, string? name) =>
        !Active || pairs.Contains($"{number}") || pairs.Contains($"{number}/") ||
        pairs.Contains($"{number}/{datatype}") ||
        names.Any(word => name?.Contains(word, StringComparison.OrdinalIgnoreCase) == true);
}

internal sealed record SvgReport(long[] Window, uint[][] Layers, int Paths, int Labels, int HiddenLabels, int SizeBytes);
internal sealed record View3DReport(string Cell, long[] Window, uint[][] Layers, int Shapes, int Vertices,
                                    int Triangles, int SizeBytes);
internal sealed record MeshLayer(uint[] Pair, string? Name, string Color, int Shapes, int Boxes, int Caps,
    int Edges, double BottomNm, double ThicknessNm, double Opacity);
internal sealed record Mesh3D(string Encoding, int ByteLength, string Cell, long[] Window, double DbuNm,
    bool ExplicitHeights, int Shapes, int Vertices, int Triangles, MeshLayer[] Layers)
{
    [System.Text.Json.Serialization.JsonIgnore]
    public byte[] Data { get; set; } = [];

    public bool Valid => Encoding == "xy-f32le-v1" && ByteLength is > 0 and <= 33554432 &&
        Window.Length == 4 && DbuNm > 0 && Layers.Length is > 0 and <= 4096 &&
        Layers.All(l => l.Pair.Length == 2 && l.ThicknessNm > 0 && l.Boxes >= 0 && l.Caps >= 0 && l.Edges >= 0) &&
        Layers.Sum(l => 16L * l.Boxes + 24L * l.Caps + 16L * l.Edges) == ByteLength;
}
internal sealed record Frame(Item[] Items, bool Truncated);
internal sealed record Item(string Kind, uint[] Layer, long[][] Points, string? Text,
    string Cell, int Element, string Path, long[]? LocalBounds, JsonElement? Occurrence = null);
internal sealed record Finding(string Cell, int? Element, string Code);
internal sealed record MaintenanceReport(long RecordsBefore, long RecordsAfter, long RemovedDuplicates,
    long RemovedVertices, long CompactedRuns, Dictionary<string, long> Findings, Finding[] Examples);
internal sealed record Check(bool CanWrite, Diagnostic[] Diagnostics, Expansion? Expansion, TextChanges? TextChanges);
internal sealed record TextChanges(long ChangedLabels);
internal sealed record Expansion(long EmittedRecords, long PreservedArrays);
internal sealed record LabelEdit(string Cell, int Element, string Expected, string Text);
internal sealed record Diagnostic(string? Cell, string Field, string Reason);
internal sealed record Comparison(bool GeometryEqual, bool StoredEqual, bool LibraryPropertiesDiffer,
    CellChange[] CellDifferences, LayerChange[] LayerDifferences, Location[]? Locations);
internal sealed record CellChange(string Cell, bool Texts, bool Placements, bool Shapes,
    bool Properties, bool Missing);
internal sealed record LayerChange(Layer Layer, int DifferingContours);
internal sealed record Location(string Cell, long[] Bounds, string Description);
internal sealed record MarkerPage(int Located, int Unlocated, int UnmatchedCells, int UnsupportedValues,
    int? NextOffset, Location[] Locations);

// Keep one local process per window. The Rust engine owns the document and all file operations.
internal sealed class Engine : IDisposable
{
    private static readonly JsonSerializerOptions Json = new() {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower
    };
    private sealed record Reply<T>(long Id, bool Ok, T? Report, string? Error);

    private readonly SemaphoreSlim pipe = new(1);
    private readonly byte[] buffer = new byte[65536];
    private Process? process;
    private long counter;
    private bool disposed;

    private static string? SourceRoot()
    {
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir != null; dir = dir.Parent)
            if (File.Exists(Path.Combine(dir.FullName, "desktop/windows/Layouttk.csproj")))
                return dir.FullName;
        return null;
    }

    public static string? Example => FindExample("openebl-mzi.oas");
    public static string? Inverter => FindExample("sky130-inv.gds");

    private static string? FindExample(string name)
    {
        var local = Path.Combine(AppContext.BaseDirectory, "examples", name);
        if (File.Exists(local)) return local;
        var source = SourceRoot() is string root
            ? Path.Combine(root, "tests/fixtures/public_layouts", name) : null;
        return File.Exists(source) ? source : null;
    }

    private static Process Start()
    {
        var path = Environment.GetEnvironmentVariable("LAYOUTTK_ENGINE");
        if (string.IsNullOrWhiteSpace(path))
        {
            path = Path.Combine(AppContext.BaseDirectory, "layouttk-engine.exe");
            if (!File.Exists(path) && SourceRoot() is string root)
                path = Path.Combine(root, "desktop/engine/target/release/layouttk-engine.exe");
        }
        if (!Path.IsPathFullyQualified(path) || !File.Exists(path))
            throw new FileNotFoundException(Ui.T("Install layouttk-engine.exe beside Layouttk.exe, " +
                "or set LAYOUTTK_ENGINE to the full path of the engine executable."));

        // The first JSON line must not be prefixed with a UTF-8 byte order mark.
        var utf8 = new UTF8Encoding(false);
        return Process.Start(new ProcessStartInfo(path) {
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            StandardInputEncoding = utf8,
            StandardOutputEncoding = utf8
        }) ?? throw new IOException(Ui.T("Could not start the layout engine."));
    }

    public Task<Document> Open(string path, bool discard = false) =>
        Send<Document>(id => new { id, op = "open", path = Path.GetFullPath(path), discard_changes = discard });

    public Task<LayerScan> ScanLayers(string path) =>
        Send<LayerScan>(id => new { id, op = "scan_layers", path = Path.GetFullPath(path) });

    public Task<Document> OpenLayers(string path, uint[][] layers, string stamp, bool discard = false) =>
        Send<Document>(id => new { id, op = "open_layers", path = Path.GetFullPath(path),
                                   layers, stamp, discard_changes = discard });

    public Task<Document> NewLayout(bool discard) =>
        Send<Document>(id => new { id, op = "new_layout", discard_changes = discard });

    public Task<MarkerPage> Markers(string path, int offset) =>
        Send<MarkerPage>(id => new { id, op = "markers", path = Path.GetFullPath(path), offset });

    public Task<PolygonInfo> Polygon(string cell, int element) =>
        Send<PolygonInfo>(id => new { id, op = "polygon_info", cell, element });

    public Task<EditReport> EditPolygon(long revision, object change, bool confirm = false,
        JsonElement? occurrence = null) =>
        Send<EditReport>(id => new { id, op = "edit_polygon", revision, change, occurrence, confirm_shared = confirm });

    public Task<EditReport> History(long revision, bool redo) =>
        Send<EditReport>(id => new { id, op = redo ? "redo" : "undo", revision });

    public Task<Frame> Render(string cell, long[] window, uint[][]? layers, double scale) =>
        Send<Frame>(id => new { id, op = "frame", cell, window, layers, dbu_per_pixel = scale });

    public Task<LayerView> LoadLayers(string? path) =>
        Send<LayerView>(id => new { id, op = "layer_view", path = path == null ? null : Path.GetFullPath(path) });

    public Task<LayerView> ExportLayers(string path, uint[][] layers) =>
        Send<LayerView>(id => new { id, op = "export_layers", path = Path.GetFullPath(path), layers });

    public Task<Mesh3D> Mesh(string cell, long[] window, uint[][] layers) =>
        Send<Mesh3D>(id => new { id, op = "mesh_3d", cell, window, layers });

    public Task<View3DReport> Export3D(string path, string cell, long[] window, uint[][] layers) =>
        Send<View3DReport>(id => new { id, op = "export_3d", path = Path.GetFullPath(path), cell, window, layers });

    public Task<SvgReport> ExportSvg(string path, string cell, long[] window, uint[][] layers,
                                     bool labels = true, bool transparent = false) =>
        Send<SvgReport>(id => new { id, op = "export_svg", path = Path.GetFullPath(path),
                                    cell, window, layers, labels, transparent });

    public Task<MaintenanceReport> Maintenance(string op) =>
        Send<MaintenanceReport>(id => new { id, op });

    public Task<Check> Preflight(string target, int? expansion = null, LabelEdit? edit = null, bool anchors = false) =>
        Send<Check>(id => new { id, op = "check", to = target, expand_repetitions = expansion,
                               label_edit = edit, oas_text_anchors = anchors });

    public Task<Check> ExportCopy(string path, int? expansion = null, LabelEdit? edit = null, bool anchors = false) =>
        Send<Check>(id => new { id, op = "export_copy", path = Path.GetFullPath(path),
                                expand_repetitions = expansion, label_edit = edit, oas_text_anchors = anchors });

    public Task<Comparison> Compare(string path, string cell) =>
        Send<Comparison>(id => new { id, op = "compare", path = Path.GetFullPath(path), cell });

    private async Task<T> Send<T>(Func<long, object> request) where T : class
    {
        await pipe.WaitAsync();
        try
        {
            ObjectDisposedException.ThrowIf(disposed, this);
            if (process is null || process.HasExited)
            {
                process?.Dispose();
                process = Start();
            }
            var id = ++counter;
            var json = JsonSerializer.Serialize(request(id), Json);
            await process.StandardInput.WriteAsync(json + "\n").ConfigureAwait(false);
            await process.StandardInput.FlushAsync().ConfigureAwait(false);
            // Use the same byte stream for the header and its optional binary
            // frame. A StreamReader can consume part of the mesh as UTF-8.
            var output = process.StandardOutput.BaseStream;
            using var line = new MemoryStream();
            int n, end;
            while (true)
            {
                n = await output.ReadAsync(buffer).ConfigureAwait(false);
                if (n == 0) throw new IOException(Ui.T("The layout engine stopped. Reopen the file to retry."));
                end = Array.IndexOf(buffer, (byte)10, 0, n);
                line.Write(buffer, 0, end < 0 ? n : end);
                if (line.Length > 32 * 1024 * 1024) throw Unexpected();
                if (end >= 0) break;
            }
            var reply = await Task.Run(() => JsonSerializer.Deserialize<Reply<T>>(
                line.GetBuffer().AsSpan(0, (int)line.Length), Json)).ConfigureAwait(false);
            if (reply is null || reply.Id != id) throw Unexpected();
            if (!reply.Ok || reply.Report is null)
                throw new InvalidDataException(Ui.T(reply.Error ?? "The operation failed."));
            if (reply.Report is Mesh3D mesh)
            {
                int tail = n - end - 1;
                if (!mesh.Valid || tail > mesh.ByteLength) throw Unexpected();
                mesh.Data = new byte[mesh.ByteLength];
                Buffer.BlockCopy(buffer, end + 1, mesh.Data, 0, tail);
                await output.ReadExactlyAsync(mesh.Data.AsMemory(tail)).ConfigureAwait(false);
            }
            return reply.Report;
        }
        finally { pipe.Release(); }
    }

    private IOException Unexpected()
    {
        if (process is { HasExited: false }) process.Kill();
        return new IOException(Ui.T("The layout engine returned an unexpected response."));
    }

    public void Dispose()
    {
        disposed = true;
        if (process == null) return;
        try { if (!process.HasExited) process.Kill(); }
        catch (InvalidOperationException) { /* The process already exited. */ }
        finally { process.Dispose(); }
    }
}
