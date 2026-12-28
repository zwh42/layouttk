using System.IO;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace Layouttk;

public partial class MainWindow
{
    // Invoked only by --smoke-test. Render our WPF visual, never the screen.
    private static void Capture(FrameworkElement content, string name)
    {
        if (Environment.GetEnvironmentVariable("LAYOUTTK_UI_CAPTURE") is not { Length: > 0 } folder)
            return;
        content.UpdateLayout();
        var bitmap = new RenderTargetBitmap((int)Math.Ceiling(content.ActualWidth),
            (int)Math.Ceiling(content.ActualHeight), 96, 96, PixelFormats.Pbgra32);
        bitmap.Render(content);
        var png = new PngBitmapEncoder();
        png.Frames.Add(BitmapFrame.Create(bitmap));
        using var stream = File.Open(Path.Combine(folder, $"{name}-{Ui.Current}.png"), FileMode.CreateNew);
        png.Save(stream);
    }

    private void SmokeLanguage(string? capture = null)
    {
        string original = Ui.Current;
        var selected = Canvas.Selection;
        var visible = layers.Where(l => l.Shown).ToArray();
        var saved = (documentPath, editRevision, modified, LayerQuery.Text, DrawLayer.Text,
                     Replacement.Text, ChangeLabel.IsChecked, active?.Name);
        foreach (var (tag, polygonName) in new[] { ("zh-CN", "多边形"), ("en", "Polygon") })
        {
            SwitchLanguage(tag, false);
            UpdateLayout();
            if (!Equals(PolygonButton.Content, polygonName) ||
                !Equals(UseSystem.Header, tag == "zh-CN" ? "跟随系统" : "System default"))
                throw new InvalidDataException($"Language binding failed: {tag}, {PolygonButton.Content}, {UseSystem.Header}");
            if (readOnly && !Title.StartsWith(Ui.T("Selected layers · Read-only · "), StringComparison.Ordinal))
                throw new InvalidDataException("Read-only state missing from title");
            if (saved != (documentPath, editRevision, modified, LayerQuery.Text, DrawLayer.Text,
                         Replacement.Text, ChangeLabel.IsChecked, active?.Name) ||
                Canvas.Selection != selected || !visible.SequenceEqual(layers.Where(l => l.Shown)))
                throw new InvalidDataException("Language change mutated document or selection");
            if (capture != null) Capture((FrameworkElement)Content, capture);
        }
        SwitchLanguage(original, false);
    }
}
