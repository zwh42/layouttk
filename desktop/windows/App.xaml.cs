using System.Windows;
using System.Windows.Data;
using System.Windows.Markup;

namespace Layouttk;

public partial class App : Application { }

// An explicit binding also works in popups and nonvisual grid columns. Neither
// inherits the main window's DataContext reliably.
public sealed class TrExtension(string key) : MarkupExtension
{
    public override object ProvideValue(IServiceProvider serviceProvider) =>
        new Binding(nameof(Ui.Caption.Value))
        {
            Source = Ui.Word(key),
            Mode = BindingMode.OneWay
        }.ProvideValue(serviceProvider);
}
