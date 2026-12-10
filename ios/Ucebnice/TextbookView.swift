import QuickLook
import SwiftUI
import UniformTypeIdentifiers
import WebKit

struct TextbookView: UIViewRepresentable {
    let root: URL
    let onLoadError: () -> Void

    func makeCoordinator() -> Coordinator {
        Coordinator(root: root, onLoadError: onLoadError)
    }

    func makeUIView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.userContentController.addScriptMessageHandler(context.coordinator, contentWorld: .page, name: "ucebnice")
        configuration.userContentController.addUserScript(WKUserScript(
            source: Self.bridgeScript,
            injectionTime: .atDocumentStart,
            forMainFrameOnly: true
        ))
        configuration.userContentController.addUserScript(WKUserScript(
            source: Self.appPresentationScript,
            injectionTime: .atDocumentEnd,
            forMainFrameOnly: true
        ))

        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.navigationDelegate = context.coordinator
        webView.uiDelegate = context.coordinator
        webView.allowsBackForwardNavigationGestures = true
        webView.isOpaque = false
        webView.backgroundColor = .clear
        webView.scrollView.backgroundColor = .clear
        #if DEBUG
        webView.isInspectable = true
        #endif
        webView.loadFileURL(root.appendingPathComponent("index.html"), allowingReadAccessTo: root)
        return webView
    }

    func updateUIView(_ webView: WKWebView, context: Context) {}

    static func dismantleUIView(_ webView: WKWebView, coordinator: Coordinator) {
        webView.stopLoading()
        webView.configuration.userContentController.removeScriptMessageHandler(forName: "ucebnice", contentWorld: .page)
        webView.navigationDelegate = nil
        webView.uiDelegate = nil
    }

    private static let bridgeScript = """
        (() => {
          const send = message => window.webkit.messageHandlers.ucebnice.postMessage(message);
          window.ucebniceApp = Object.freeze({
            loadReadingProgress: subject => send({ action: 'loadProgress', subject }),
            saveReadingProgress: progress => send({ action: 'saveProgress', progress }),
            copyWorksheet: url => send({ action: 'copyWorksheet', url }),
            printWorksheet: () => send({ action: 'printWorksheet' }),
          });
        })();
        """

    private static let appPresentationScript = """
        (() => {
          const page = document.documentElement;
          const { root, view } = page.dataset;
          const brand = document.querySelector('.topbar .brand');
          if (location.protocol !== 'file:' || !root || !brand) return;

          const stylesheet = document.createElement('link');
          stylesheet.rel = 'stylesheet';
          stylesheet.href = root + 'assets/ios/textbook.css';
          document.head.append(stylesheet);
          page.dataset.appPlatform = 'ios';

          brand.href = view === 'library' ? '#obsah' : root + 'index.html';
          brand.querySelector('strong').textContent = 'SZŠ';
          brand.querySelector('span').textContent = 'Knižnica';
          brand.setAttribute('aria-label', 'SZŠ Knižnica');
        })();
        """

    final class Coordinator: NSObject, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandlerWithReply {
        private let root: URL
        private let contentPrefix: String
        private let onLoadError: () -> Void
        private let defaults = UserDefaults.standard
        private let publicRoot = URL(string: "https://skola-szspo.github.io/UcebneMaterialyMaseri/")!

        init(root: URL, onLoadError: @escaping () -> Void) {
            let resolvedRoot = root.standardizedFileURL.resolvingSymlinksInPath()
            self.root = resolvedRoot
            contentPrefix = resolvedRoot.path + "/"
            self.onLoadError = onLoadError
        }

        private func relativePath(of url: URL) -> String? {
            guard url.isFileURL else { return nil }
            let path = url.standardizedFileURL.resolvingSymlinksInPath().path
            guard path.hasPrefix(contentPrefix) else { return nil }
            return String(path.dropFirst(contentPrefix.count))
        }

        func webView(
            _ webView: WKWebView,
            decidePolicyFor action: WKNavigationAction,
            decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
        ) {
            guard let url = action.request.url else {
                decisionHandler(.cancel)
                return
            }
            if action.targetFrame == nil || relativePath(of: url) != nil {
                decisionHandler(.allow)
                return
            }
            decisionHandler(.cancel)
            openExternalLink(action, url: url)
        }

        func webView(
            _ webView: WKWebView,
            createWebViewWith configuration: WKWebViewConfiguration,
            for action: WKNavigationAction,
            windowFeatures: WKWindowFeatures
        ) -> WKWebView? {
            guard action.targetFrame == nil, let url = action.request.url else { return nil }
            if relativePath(of: url) != nil {
                if UTType(filenameExtension: url.pathExtension)?.conforms(to: .image) == true {
                    showImage(url, in: webView)
                } else {
                    webView.loadFileRequest(action.request, allowingReadAccessTo: root)
                }
            } else {
                openExternalLink(action, url: url)
            }
            return nil
        }

        private func openExternalLink(_ action: WKNavigationAction, url: URL) {
            guard action.navigationType == .linkActivated, ["http", "https", "mailto"].contains(url.scheme?.lowercased()) else { return }
            UIApplication.shared.open(url)
        }

        private func showImage(_ url: URL, in webView: WKWebView) {
            guard let presenter = webView.window?.rootViewController, presenter.presentedViewController == nil else { return }
            let navigation = UINavigationController(rootViewController: TextbookImagePreview(url: url))
            navigation.modalPresentationStyle = .pageSheet
            presenter.present(navigation, animated: true)
        }

        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: any Error) {
            handleLoadError(error)
        }

        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: any Error) {
            handleLoadError(error)
        }

        func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
            onLoadError()
        }

        private func handleLoadError(_ error: any Error) {
            let error = error as NSError
            if error.domain == NSURLErrorDomain && error.code == NSURLErrorCancelled { return }
            onLoadError()
        }

        func userContentController(
            _ controller: WKUserContentController,
            didReceive message: WKScriptMessage,
            replyHandler reply: @escaping (Any?, String?) -> Void
        ) {
            guard message.frameInfo.isMainFrame,
                  let frameURL = message.frameInfo.request.url,
                  let page = relativePath(of: frameURL),
                  let body = message.body as? [String: Any],
                  let action = body["action"] as? String else {
                reply(nil, "Neplatná požiadavka.")
                return
            }
            switch action {
            case "loadProgress":
                guard let subject = body["subject"] as? String,
                      subject.isEmpty || validSubject(subject) else {
                    reply(nil, "Neplatný predmet.")
                    return
                }
                reply(defaults.dictionary(forKey: progressKey(subject)) as Any? ?? NSNull(), nil)
            case "saveProgress":
                guard let progress = body["progress"] as? [String: String],
                      let subject = progress["subject"], validSubject(subject),
                      progress["page"] == page, page.hasPrefix("predmety/\(subject)/kapitoly/") else {
                    reply(nil, "Neplatná téma.")
                    return
                }
                defaults.set(progress, forKey: progressKey(subject))
                defaults.set(progress, forKey: progressKey(""))
                reply(true, nil)
            case "copyWorksheet":
                guard frameURL.lastPathComponent == "pracovne-listy.html",
                      let value = body["url"] as? String, let localURL = URL(string: value),
                      relativePath(of: localURL) == page,
                      let query = URLComponents(url: localURL, resolvingAgainstBaseURL: false)?.percentEncodedQuery,
                      var publicURL = URLComponents(url: publicRoot.appendingPathComponent(page), resolvingAgainstBaseURL: false)
                else {
                    reply(nil, "Neplatný odkaz na pracovný list.")
                    return
                }
                publicURL.percentEncodedQuery = query
                guard let url = publicURL.url else {
                    reply(nil, "Odkaz na pracovný list sa nepodarilo vytvoriť.")
                    return
                }
                UIPasteboard.general.string = url.absoluteString
                reply(true, nil)
            case "printWorksheet":
                guard frameURL.lastPathComponent == "pracovne-listy.html",
                      let webView = message.webView, printWorksheet(webView) else {
                    reply(nil, "Tlač nie je dostupná.")
                    return
                }
                reply(true, nil)
            default:
                reply(nil, "Neznáma požiadavka.")
            }
        }

        private func validSubject(_ subject: String) -> Bool {
            subject.range(of: "^[a-z0-9]+(?:-[a-z0-9]+)*$", options: .regularExpression) != nil
        }

        private func progressKey(_ subject: String) -> String {
            "ucebnice.reading-progress.v1.\(subject.isEmpty ? "latest" : "subject.\(subject)")"
        }

        private func printWorksheet(_ webView: WKWebView) -> Bool {
            guard UIPrintInteractionController.isPrintingAvailable else { return false }
            let printer = UIPrintInteractionController.shared
            let info = UIPrintInfo(dictionary: nil)
            info.jobName = "Učebnice – pracovný list"
            printer.printInfo = info
            printer.printFormatter = webView.viewPrintFormatter()
            let presented = printer.present(animated: true) { controller, _, _ in
                controller.printFormatter = nil
            }
            if !presented { printer.printFormatter = nil }
            return presented
        }
    }
}

private final class TextbookImagePreview: QLPreviewController, QLPreviewControllerDataSource {
    private let imageURL: URL

    init(url: URL) {
        imageURL = url
        super.init(nibName: nil, bundle: nil)
        dataSource = self
        navigationItem.leftBarButtonItem = UIBarButtonItem(
            title: "Zavrieť",
            style: .done,
            target: self,
            action: #selector(closePreview)
        )
    }

    required init?(coder: NSCoder) {
        return nil
    }

    func numberOfPreviewItems(in controller: QLPreviewController) -> Int { 1 }

    func previewController(_ controller: QLPreviewController, previewItemAt index: Int) -> any QLPreviewItem {
        imageURL as NSURL
    }

    @objc private func closePreview() {
        dismiss(animated: true)
    }
}
