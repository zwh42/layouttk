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
        // Content can be transparent over the native window surface.
        var backdrop = new DrawingVisual();
        using (var context = backdrop.RenderOpen())
        {
            var window = Window.GetWindow(content);
            var area = new Rect(content.RenderSize);
            context.DrawRectangle(SystemColors.WindowBrush, null, area);
            if (window?.Background is Brush brush)
                context.DrawRectangle(brush, null, area);
        }
        bitmap.Render(backdrop);
        bitmap.Render(content);
        var png = new PngBitmapEncoder();
        png.Frames.Add(BitmapFrame.Create(bitmap));
        using var stream = File.Open(Path.Combine(folder, $"{name}-{Ui.Current}.png"), FileMode.CreateNew);
        png.Save(stream);
    }

    private void CaptureSheet(Window sheet, string name)
    {
        sheet.Owner = this;
        sheet.ShowActivated = false;
        sheet.ShowInTaskbar = false;
        sheet.Show();
        try
        {
            // Wait for the first DataGrid column measurement and rendering.
            sheet.Dispatcher.Invoke(sheet.UpdateLayout, System.Windows.Threading.DispatcherPriority.ContextIdle);
            if (sheet is PolygonEditor editor) editor.CheckCoordinateColumns();
            Capture((FrameworkElement)VisualTreeHelper.GetChild(sheet, 0), name);
        }
        finally { sheet.Close(); }
    }

    private void CaptureVertices(PolygonInfo info, bool isolate)
    {
        if (string.IsNullOrEmpty(Environment.GetEnvironmentVariable("LAYOUTTK_UI_CAPTURE"))) return;
        string original = Ui.Current;
        foreach (string tag in new[] { "zh-CN", "en" })
        {
            SwitchLanguage(tag, false);
            CaptureSheet(new PolygonEditor(info, dbuNm, dbuPm, (_, _) => Task.CompletedTask, isolate), "vertices");
        }
        SwitchLanguage(original, false);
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
            if (capture == "document" && cells.Count == 1 && CellTreeRow.ActualHeight > 100)
                throw new InvalidDataException("The flat cell tree should leave room for the layer list.");
            if (capture != null) Capture((FrameworkElement)Content, capture);
            if (capture == "document" && active != null &&
                !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("LAYOUTTK_UI_CAPTURE")))
                CaptureSheet(new AreaDialog(active.Name, dbuNm, visible.Length, Canvas.Snapshot.Window()), "area");
        }
        SwitchLanguage(original, false);
    }
}
