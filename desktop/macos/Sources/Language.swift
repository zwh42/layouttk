import Foundation

/// Only interface strings use this preference. Engineering identifiers, paths,
/// numeric serialization and engine requests are never passed to a translator.
enum InterfaceLanguage: String, CaseIterable {
    case system, english = "en", chinese = "zh-CN"
    static let preference = "LayouttkLanguage"

    static var current: Self {
        Self(rawValue: UserDefaults.standard.string(forKey: preference) ?? "") ?? .system
    }

    func resolved(preferred: [String]) -> Self {
        guard self == .system else { return self }
        let supported = Bundle.preferredLocalizations(from: ["en", "zh-Hans"], forPreferences: preferred)
        return supported.first == "zh-Hans" ? .chinese : .english
    }

    private static let preferred = InterfaceLanguage.system.resolved(preferred: Locale.preferredLanguages)
    private static let en = resources("en"), zh = resources("zh-Hans")

    private static func resources(_ name: String) -> Bundle {
        guard let url = Bundle.main.url(forResource: name, withExtension: "lproj") else { return .main }
        return Bundle(url: url) ?? .main
    }

    private var isChinese: Bool { (self == .system ? Self.preferred : self) == .chinese }
    var locale: Locale { Locale(identifier: isChinese ? "zh-Hans" : "en") }
    var bundle: Bundle { isChinese ? Self.zh : Self.en }

    func message(_ key: String) -> String {
        bundle.localizedString(forKey: key, value: key, table: nil)
    }

    func text(_ key: String.LocalizationValue) -> String {
        String(localized: key, bundle: bundle, locale: locale)
    }
}

/// AppKit dialogs and worker errors don't inherit SwiftUI's locale.
func localText(_ key: String.LocalizationValue) -> String {
    InterfaceLanguage.current.text(key)
}

func localMessage(_ key: String) -> String {
    InterfaceLanguage.current.message(key)
}
