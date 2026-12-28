using System.ComponentModel;
using System.Globalization;
using System.IO;
using System.Text.Json;

namespace Layouttk;

// The language controls only the UI. Do not change number parsing, filenames,
// command tokens, or culture-sensitive layout coordinates with this preference.
internal static class Ui
{
    private static readonly Dictionary<string, string> Chinese = Load();
    private static readonly Dictionary<string, Caption> Captions = [];
    private static string Folder => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "layouttk");
    private static string Preference => Path.Combine(Folder, "language");
    internal static string Current { get; private set; } = Initial();

    private static Dictionary<string, string> Load()
    {
        using var stream = typeof(Ui).Assembly.GetManifestResourceStream("layouttk.zh-CN.json")
            ?? throw new FileNotFoundException("Missing layouttk.zh-CN.json");
        return JsonSerializer.Deserialize<Dictionary<string, string>>(stream)!;
    }

    private static bool Supported(string? name) => name is "system" or "en" or "zh-CN";

    private static string Initial()
    {
        string? name = Environment.GetEnvironmentVariable("LAYOUTTK_LANGUAGE");
        if (Supported(name)) return name!;
        try
        {
            name = File.ReadAllText(Preference).Trim();
            return Supported(name) ? name : "system";
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            return "system";
        }
    }

    private static bool IsChinese => Current == "zh-CN" ||
        (Current == "system" && CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "zh");

    internal static string T(string text) => IsChinese ? Chinese.GetValueOrDefault(text, text) : text;

    // Format after lookup. Cell and layer names are values, never catalog keys.
    internal static string F(FormattableString value) =>
        string.Format(CultureInfo.CurrentCulture, T(value.Format), value.GetArguments());

    internal static Caption Word(string key)
    {
        if (!Captions.TryGetValue(key, out var caption)) Captions[key] = caption = new Caption(key);
        return caption;
    }

    internal sealed class Caption(string key) : INotifyPropertyChanged
    {
        public string Value => T(key);
        public event PropertyChangedEventHandler? PropertyChanged;
        internal void Refresh() => PropertyChanged?.Invoke(this, new(nameof(Value)));
    }

    internal static bool Switch(string name, bool save)
    {
        if (!Supported(name)) throw new ArgumentOutOfRangeException(nameof(name));
        Current = name;
        foreach (var caption in Captions.Values.ToArray()) caption.Refresh();
        if (!save) return true;
        string temp = Path.Combine(Folder, Path.GetRandomFileName());
        try
        {
            Directory.CreateDirectory(Folder);
            File.WriteAllText(temp, name);
            File.Move(temp, Preference, overwrite: true);
            return true;
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        {
            try { File.Delete(temp); }
            catch (Exception cleanup) when (cleanup is IOException or UnauthorizedAccessException) { }
            return false;
        }
    }
}
