#import <WebKit/WebKit.h>
#import <AppKit/AppKit.h>

// Keep WebKit's one-shot decision block in Objective-C.
@interface SparkyNavigationDelegate : NSObject <WKNavigationDelegate>
@property(nonatomic,copy) NSString *localHost;
@property(nonatomic) BOOL ready;
@end

@implementation SparkyNavigationDelegate
- (void)webView:(WKWebView *)webView decidePolicyForNavigationAction:(WKNavigationAction *)action
    decisionHandler:(void (^)(WKNavigationActionPolicy))decide {
    NSURL *url = action.request.URL;
    BOOL clean = url && !url.user && !url.password;
    BOOL https = clean && [url.scheme isEqualToString:@"https"] && !url.port;
    BOOL project = https && [url.host isEqualToString:@"sparky-project.online"];
    BOOL local = clean && [url.scheme isEqualToString:@"http"] &&
        [url.host isEqualToString:@"127.0.0.1"] && url.port &&
        [[NSString stringWithFormat:@"127.0.0.1:%@",url.port] isEqualToString:self.localHost] &&
        [url.path isEqualToString:@"/match.html"];
    if (project || local) {
        if (action.targetFrame) { decide(WKNavigationActionPolicyAllow); return; }
        decide(WKNavigationActionPolicyCancel);
        [webView loadRequest:action.request];
        return;
    }
    decide(WKNavigationActionPolicyCancel);
    if (https && action.navigationType == WKNavigationTypeLinkActivated &&
        [url.host isEqualToString:@"t.me"] && [url.path isEqualToString:@"/SparkyProject_bot/sparkyid"] &&
        [url.query rangeOfString:@"^startapp=[A-Za-z0-9_-]{1,512}$" options:NSRegularExpressionSearch].location == 0 &&
        url.query.length)
        [[NSWorkspace sharedWorkspace] openURL:url];
}
- (void)webView:(WKWebView *)view didFinishNavigation:(WKNavigation *)navigation {
    self.ready = YES;
}
- (void)webView:(WKWebView *)view didFailProvisionalNavigation:(WKNavigation *)navigation withError:(NSError *)error {
    NSLog(@"Sparky web navigation failed: %@ %ld",error.domain,(long)error.code);
}
@end

