using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.Json;

namespace Layouttk;

internal sealed record Document(double DbuNm, string[] TopCells, Cell[] Cells, Layer[] Layers,
    bool Dirty, bool CanUndo, bool CanRedo, ulong Revision);
internal sealed record Cell(string Name, long[]? Bounds, string[] Dependencies);
internal sealed record Layer(uint Number, uint Datatype, string? Name)
{
    public override string ToString() => $"{Number}/{Datatype}";
}
internal sealed record StoredGeometry(string Kind, long[][] Points, uint[] Layer, long? Width);
internal sealed record Frame(Item[] Items, bool Truncated, long[][]? SnapPoints = null, bool SnapTruncated = false);
internal sealed record RingParameters(uint[] Layer, long Radius, long Width, long Gap, long Length);
internal sealed record Placement(string Target, long[] Origin, double Angle, bool Mirror,
    double Magnification, bool Array, RingParameters? Pcell);
internal sealed record Item(string Kind, uint[] Layer, long[][] Points, string? Text,
    string Cell, int Element, string Path, long[]? LocalBounds, int? InstanceElement,
    bool Editable = false, bool BooleanEligible = false);
internal sealed record RuleReport(int Checked, int Skipped, bool Truncated, RuleIssue[] Issues, string[]? Notes = null);
internal sealed record RuleIssue(string Rule, int[] Elements, long[] Bounds, ulong Actual, ulong Required,
    string[]? Sources = null, long[]? Focus = null);
internal sealed record Check(bool CanWrite, Diagnostic[] Diagnostics);
internal sealed record Diagnostic(string? Cell, string Field, string Reason);
internal sealed record Comparison(bool GeometryEqual, bool StoredEqual, bool LibraryPropertiesDiffer,
    CellChange[] CellDifferences, LayerChange[] LayerDifferences, Location[]? Locations);
internal sealed record CellChange(string Cell, bool Texts, bool Placements, bool Shapes,
    bool Properties, bool Missing);
internal sealed record LayerChange(Layer Layer, int DifferingContours);
internal sealed record Location(string Cell, long[] Bounds, string Description);

// Keep one local process per window. The Rust engine owns the document and all file operations.
internal sealed class Engine : IDisposable
{
    private static readonly JsonSerializerOptions Json = new() {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower
    };
    private sealed record Reply<T>(long Id, bool Ok, T? Report, string? Error);

    private readonly SemaphoreSlim pipe = new(1);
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

    public static string? Example
    {
        get {
            const string name = "openebl-mzi.oas";
            var local = Path.Combine(AppContext.BaseDirectory, "examples", name);
            if (File.Exists(local)) return local;
            var source = SourceRoot() is string root
                ? Path.Combine(root, "tests/fixtures/public_layouts", name) : null;
            return File.Exists(source) ? source : null;
        }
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
            throw new FileNotFoundException("Install layouttk-engine.exe beside Layouttk.exe, " +
                "or set LAYOUTTK_ENGINE to the full path of the engine executable.");

        // The first JSON line must not be prefixed with a UTF-8 byte order mark.
        var utf8 = new UTF8Encoding(false);
        return Process.Start(new ProcessStartInfo(path) {
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            StandardInputEncoding = utf8,
            StandardOutputEncoding = utf8
        }) ?? throw new IOException("Could not start the layout engine.");
    }

    public Task<Document> Open(string path) =>
        Send<Document>(id => new { id, op = "open", path = Path.GetFullPath(path) });

    public Task<Document> New() =>
        Send<Document>(id => new { id, op = "new", cell = "TOP", dbu_nm = 1.0 });

    public Task<Document> AddCell(string name) =>
        Send<Document>(id => new { id, op = "add_cell", name });

    public Task<Document> Draw(string cell, uint[] layer, string kind, long[][] points, long width) =>
        Send<Document>(id => kind == "path"
            ? new { id, op = "draw", cell, layer, kind, points, width }
            : new { id, op = "draw", cell, layer, kind, points });

    public Task<StoredGeometry> Geometry(string cell, int element) =>
        Send<StoredGeometry>(id => new { id, op = "geometry", cell, element });

    public Task<Document> Reshape(string cell, int element, long[][] points, long? width) =>
        Send<Document>(id => width.HasValue
            ? new { id, op = "reshape", cell, element, points, width }
            : new { id, op = "reshape", cell, element, points });

    public Task<Document> Translate(string cell, int[] elements, long dx, long dy) =>
        Send<Document>(id => new { id, op = "translate", cell, elements, dx, dy });

    public Task<Document> Delete(string cell, int[] elements) =>
        Send<Document>(id => new { id, op = "delete", cell, elements });

    public Task<Document> Boolean(string cell, int[] elements, string operation, uint[] layer, bool keepOriginals) =>
        Send<Document>(id => new { id, op = "boolean", cell, elements, operation, layer, keepOriginals });

    public Task<Document> Transform(string cell, int[] elements, string operation, long[]? pivot = null) =>
        Send<Document>(id => pivot == null
            ? new { id, op = "transform", cell, elements, operation }
            : new { id, op = "transform", cell, elements, operation, pivot });

    public Task<Document> Duplicate(string cell, int[] elements, int columns, int rows, long dx, long dy) =>
        Send<Document>(id => new { id, op = "duplicate", cell, elements, columns, rows, dx, dy });

    public Task<Document> Relayer(string cell, int[] elements, uint[] layer) =>
        Send<Document>(id => new { id, op = "relayer", cell, elements, layer });

    public Task<Document> LayerBoolean(string cell, uint[] left, uint[] right, string operation, uint[] layer) =>
        Send<Document>(id => new { id, op = "layer_boolean", cell, left, right, operation, layer });

    public Task<Document> Ring(string cell, uint[] layer, long[] center, long radius, long width, long gap, long length) =>
        Send<Document>(id => new { id, op = "ring", cell, layer, center, radius, width, gap, length });

    public Task<RuleReport> InspectRules(string cell, uint[] layer, long grid, long minWidth, long minSpace) =>
        Send<RuleReport>(id => new { id, op = "inspect_rules", cell, layer, grid, minWidth, minSpace });

    public Task<RuleReport> Drc(string cell, uint[] layer, long grid, long minWidth, long minSpace, long minArea) =>
        Send<RuleReport>(id => new { id, op = "drc", cell, layer, grid, minWidth, minSpace, minArea });

    public Task<Placement> Instance(string cell, int element) =>
        Send<Placement>(id => new { id, op = "instance", cell, element });

    public Task<Document> Place(string cell, string target, long[] origin, double angle, bool mirror, int? element = null) =>
        Send<Document>(id => element.HasValue
            ? new { id, op = "place", cell, target, origin, angle, mirror, element }
            : new { id, op = "place", cell, target, origin, angle, mirror });

    public Task<Document> RemoveInstance(string cell, int element) =>
        Send<Document>(id => new { id, op = "remove_instance", cell, element });

    public Task<Document> RingPcell(string cell, long[] center, RingParameters parameters, int? element = null) =>
        Send<Document>(id => element.HasValue
            ? new { id, op = "ring_pcell", cell, center, parameters, element }
            : new { id, op = "ring_pcell", cell, center, parameters });

    public Task<Document> Move(string cell, int element, long dx, long dy) =>
        Send<Document>(id => new { id, op = "move", cell, element, dx, dy });

    public Task<Document> SetText(string cell, int element, string text) =>
        Send<Document>(id => new { id, op = "set_text", cell, element, text });

    public Task<Document> Undo() => Send<Document>(id => new { id, op = "undo" });
    public Task<Document> Redo() => Send<Document>(id => new { id, op = "redo" });

    public Task<Document> SaveAs(string path) =>
        Send<Document>(id => new { id, op = "save_as", path = Path.GetFullPath(path) });

    public Task<Frame> Render(string cell, long[] window, uint[][]? layers, double scale) =>
        Send<Frame>(id => new { id, op = "frame", cell, window, layers, dbu_per_pixel = scale });

    public Task<Check> Preflight(string target) =>
        Send<Check>(id => new { id, op = "check", to = target });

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
            if (Encoding.UTF8.GetByteCount(json) >= 1024 * 1024)
                throw new InvalidDataException("Request exceeds 1 MiB. Shorten the label or select fewer layers.");
            await process.StandardInput.WriteAsync(json + "\n").ConfigureAwait(false);
            await process.StandardInput.FlushAsync().ConfigureAwait(false);
            string line = await process.StandardOutput.ReadLineAsync().ConfigureAwait(false)
                ?? throw new IOException("The layout engine stopped. Reopen the file to retry.");
            var reply = await Task.Run(() => JsonSerializer.Deserialize<Reply<T>>(line, Json));
            if (reply is null || reply.Id != id)
                throw new IOException("The layout engine returned an unexpected response.");
            if (!reply.Ok || reply.Report is null)
                throw new InvalidDataException(reply.Error ?? "The operation failed.");
            return reply.Report;
        }
        finally { pipe.Release(); }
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
