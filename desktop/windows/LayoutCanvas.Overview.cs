using System.Windows;
using System.Windows.Media;

namespace Layouttk;

public sealed partial class LayoutCanvas
{
    private const double MapWidth = 150, MapHeight = 95, MapPadding = 9;
    private View? overview;
    private StreamGeometry? overviewContours;

    private static View? OverviewView(long[]? cell)
    {
        if (cell is not [var left, var bottom, var right, var top]) return null;
        var midpoint = new World(((decimal)left + right) / 2, ((decimal)bottom + top) / 2);
        double pitch = Math.Max((double)((decimal)right - left) / (MapWidth - 2 * MapPadding),
            (double)((decimal)top - bottom) / (MapHeight - 2 * MapPadding));
        return pitch > 0 ? new View(midpoint, pitch, MapWidth, MapHeight) : null;
    }

    internal Rect OverviewBounds
    {
        get
        {
            if (overview == null || bounds is not [var left, var bottom, var right, var top] ||
                ActualWidth < 390 || ActualHeight < 255 || HasHandles || vertices.Count > 0 || movingSelection ||
                Tool == Mode.Marquee && down.HasValue || first.HasValue && !second.HasValue)
                return Rect.Empty;
            bool zoomed = (double)((decimal)right - left) > ActualWidth * scale ||
                (double)((decimal)top - bottom) > ActualHeight * scale;
            return zoomed ? new Rect(ActualWidth - MapWidth - 12, 12, MapWidth, MapHeight) : Rect.Empty;
        }
    }

    // Cache miniature outlines only from a complete fit of the current cell and visible layers.
    // Large or incomplete frames still get a navigator based on exact cell extents.
    private void CacheOverview(Frame frame, View view)
    {
        if (overviewContours != null || overview is not View map || frame.Truncated ||
            frame.Items.Length > 5000 || bounds is not [var left, var bottom, var right, var top]) return;
        var window = view.Window();
        if (window[0] > left || window[1] > bottom || window[2] < right || window[3] < top) return;
        if (frame.Items.Sum(item => (long)item.Points.Length) > 80000) return;
        var contours = new StreamGeometry();
        using (var path = contours.Open())
        {
            foreach (var item in frame.Items)
            {
                if (item.Points.Length < 2 || item.Kind == "text") continue;
                Point Project(long[] p) => map.Screen(new(p[0], p[1]));
                path.BeginFigure(Project(item.Points[0]), false, true);
                for (int i = 1; i < item.Points.Length; i++)
                    path.LineTo(Project(item.Points[i]), true, false);
            }
        }
        contours.Freeze();
        overviewContours = contours;
    }

    internal bool RecenterOverview(Point point)
    {
        var box = OverviewBounds;
        if (!box.Contains(point) || overview is not View map ||
            bounds is not [var left, var bottom, var right, var top]) return false;
        var target = map.At(new Point(point.X - box.X, point.Y - box.Y));
        center = new(Math.Clamp(target.X, left, right), Math.Clamp(target.Y, bottom, top));
        Refresh();
        return true;
    }

    private void DrawOverview(DrawingContext dc)
    {
        var box = OverviewBounds;
        if (box.IsEmpty || overview is not View map ||
            bounds is not [var left, var bottom, var right, var top]) return;
        dc.PushTransform(new TranslateTransform(box.X, box.Y));
        var panel = new Rect(box.Size);
        dc.DrawRoundedRectangle(Backdrop, new Pen(Grid.Brush, 1.5), panel, 7, 7);
        var cell = new Rect(map.Screen(new(left, bottom)), map.Screen(new(right, top)));
        dc.DrawRectangle(null, Grid, cell);
        if (overviewContours != null)
        {
            dc.PushOpacity(0.52);
            dc.DrawGeometry(null, new Pen(Highlight.Brush, 0.9), overviewContours);
            dc.Pop();
        }

        // Clamp each edge to the inset panel. Even a view beyond the cell retains a visible marker.
        panel.Inflate(-5, -5);
        Point Project(Point corner)
        {
            var p = map.Screen(Current.At(corner));
            return new(Math.Clamp(p.X, panel.Left, panel.Right), Math.Clamp(p.Y, panel.Top, panel.Bottom));
        }
        var viewport = new Rect(Project(new Point()), Project(new Point(ActualWidth, ActualHeight)));
        viewport.Inflate(Math.Max(0, (3 - viewport.Width) / 2), Math.Max(0, (3 - viewport.Height) / 2));
        dc.PushOpacity(0.14);
        dc.DrawRectangle(palette.Selection.Brush, null, viewport);
        dc.Pop();
        dc.DrawRectangle(null, palette.Selection, viewport);
        dc.Pop();
    }
}
