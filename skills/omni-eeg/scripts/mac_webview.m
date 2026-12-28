// Local desktop shell for a bundled Omni Runtime app. No browser or JS bridge.
#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>

@interface OmniShell : NSObject <NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate>
@property(strong) NSWindow *window;
@property(strong) WKWebView *home, *settings;
@property(strong) NSTextField *message;
@property(strong) NSButton *back;
@property(strong) NSTask *backend;
@property(strong) NSPipe *events;
@property(strong) NSMutableData *buffer;
@property(copy) NSString *title;
@property(copy) NSNumber *homePort, *settingsPort;
@property BOOL closing;
@end

@implementation OmniShell
- (void)applicationDidFinishLaunching:(NSNotification *)note {
    NSBundle *bundle = NSBundle.mainBundle;
    self.title = [bundle objectForInfoDictionaryKey:@"CFBundleDisplayName"];
    NSMenu *bar = [NSMenu new];
    NSMenu *app = [NSMenu new];
    [bar addItemWithTitle:@"" action:nil keyEquivalent:@""].submenu = app;
    [app addItemWithTitle:@"关闭窗口" action:@selector(performClose:) keyEquivalent:@"w"];
    [app addItemWithTitle:@"隐藏" action:@selector(hide:) keyEquivalent:@"h"];
    [app addItemWithTitle:[@"退出 " stringByAppendingString:self.title] action:@selector(terminate:) keyEquivalent:@"q"];
    NSMenu *edit = [[NSMenu alloc] initWithTitle:@"编辑"];
    [bar addItemWithTitle:@"编辑" action:nil keyEquivalent:@""].submenu = edit;
    [edit addItemWithTitle:@"剪切" action:@selector(cut:) keyEquivalent:@"x"];
    [edit addItemWithTitle:@"复制" action:@selector(copy:) keyEquivalent:@"c"];
    [edit addItemWithTitle:@"粘贴" action:@selector(paste:) keyEquivalent:@"v"];
    [edit addItemWithTitle:@"全选" action:@selector(selectAll:) keyEquivalent:@"a"];
    NSApp.mainMenu = bar;
    NSRect screen = NSScreen.mainScreen.visibleFrame;
    NSRect rect = NSMakeRect(0,0,MIN(1120,screen.size.width-36),MIN(800,screen.size.height-64));
    self.window = [[NSWindow alloc] initWithContentRect:rect styleMask:
        NSWindowStyleMaskTitled|NSWindowStyleMaskClosable|NSWindowStyleMaskMiniaturizable|NSWindowStyleMaskResizable
        backing:NSBackingStoreBuffered defer:NO];
    self.window.title = self.title;
    self.window.delegate = self;
    self.window.releasedWhenClosed = NO;
    self.window.contentMinSize = NSMakeSize(830,580);
    self.message = [NSTextField wrappingLabelWithString:@"正在启动本机服务…"];
    self.message.frame = NSInsetRect(rect,32,rect.size.height/2-44);
    self.message.alignment = NSTextAlignmentCenter;
    self.message.autoresizingMask = NSViewWidthSizable|NSViewMinYMargin|NSViewMaxYMargin;
    [self.window.contentView addSubview:self.message];
    [self.window center];
    [self.window makeKeyAndOrderFront:nil];
    [NSApp activateIgnoringOtherApps:YES];

    NSURL *root = bundle.resourceURL;
    self.backend = [NSTask new];
    self.backend.currentDirectoryURL = root;
    self.backend.executableURL = [root URLByAppendingPathComponent:@"engine/bin/python3.12"];
    NSString *entry = [bundle objectForInfoDictionaryKey:@"OmniEntry"];
    self.backend.arguments = @[@"-IB",@"-X",@"utf8",[@"app/" stringByAppendingString:entry],@"--port",@"0",@"--no-browser"];
    NSMutableDictionary *env = [NSProcessInfo.processInfo.environment mutableCopy];
    env[@"OMNI_MAC_WEBVIEW"] = @"1";
    self.backend.environment = env;
    self.backend.standardInput = NSFileHandle.fileHandleWithNullDevice;
    self.events = [NSPipe pipe];
    self.backend.standardOutput = self.events;
    self.buffer = [NSMutableData data];
    __weak OmniShell *weakSelf = self;
    self.events.fileHandleForReading.readabilityHandler = ^(NSFileHandle *handle) {
        NSData *data = handle.availableData;
        if (!data.length) {handle.readabilityHandler = nil; return;}
        dispatch_async(dispatch_get_main_queue(), ^{[weakSelf consume:data];});
    };
    self.backend.terminationHandler = ^(NSTask *task) {
        dispatch_async(dispatch_get_main_queue(), ^{
            if (!weakSelf.closing) [weakSelf failure:@"本机服务已停止，请退出后重新打开应用。"];
        });
    };
    if (![self.backend launchAndReturnError:nil]) [self failure:@"无法启动本机服务，请检查应用是否解压完整。"];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,20*NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        if (!weakSelf.home && weakSelf.backend.running) [weakSelf failure:@"启动超时，请退出后重新打开应用。"];
    });
}
- (void)failure:(NSString *)text {
    self.message.stringValue = text;
    self.home.hidden = YES;
    self.settings.hidden = YES;
    self.message.hidden = NO;
}
- (WKWebView *)viewForRect:(NSRect)rect {
    WKWebViewConfiguration *cfg = [WKWebViewConfiguration new];
    cfg.websiteDataStore = WKWebsiteDataStore.nonPersistentDataStore;
    WKWebView *web = [[WKWebView alloc] initWithFrame:rect configuration:cfg];
    web.autoresizingMask = NSViewWidthSizable|NSViewHeightSizable;
    web.navigationDelegate = self;
    web.UIDelegate = self;
    [self.window.contentView addSubview:web];
    return web;
}
- (void)consume:(NSData *)data {
    if (self.closing) return;
    [self.buffer appendData:data];
    NSData *newline = [@"\n" dataUsingEncoding:NSUTF8StringEncoding];
    for (;;) {
        NSRange r = [self.buffer rangeOfData:newline options:0 range:NSMakeRange(0,self.buffer.length)];
        if (r.location==NSNotFound) break;
        NSString *line = [[NSString alloc] initWithBytes:self.buffer.bytes length:r.location encoding:NSUTF8StringEncoding];
        [self.buffer replaceBytesInRange:NSMakeRange(0,r.location+1) withBytes:NULL length:0];
        if (!line) continue;
        if (!self.home && [line hasPrefix:@"http://127.0.0.1:"]) {
            NSURL *url = [NSURL URLWithString:line];
            if (!url.port || ![url.host isEqual:@"127.0.0.1"] || ![url.path isEqual:@"/"]) continue;
            self.homePort = url.port;
            self.home = [self viewForRect:self.window.contentView.bounds];
            self.message.hidden = YES;
            [self.home loadRequest:[NSURLRequest requestWithURL:url]];
        } else if (self.home && [line hasPrefix:@"OMNI_SETTINGS "] && !self.settings) {
            NSArray<NSString *> *parts = [line componentsSeparatedByString:@" "];
            if (parts.count!=2 && parts.count!=3) continue;
            NSInteger port = parts[1].integerValue;
            if (port<=0 || port>65535 || port==self.homePort.integerValue) continue;
            self.settingsPort = @(port);
            NSString *target = [NSString stringWithFormat:@"http://127.0.0.1:%ld/",(long)port];
            if (parts.count==3) target=[target stringByAppendingFormat:@"?access=%@",parts[2]];
            NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:[NSURL URLWithString:target]];
            self.home.hidden = YES;
            self.window.title = @"Omni Runtime · 设备设置";
            NSRect rect = self.window.contentView.bounds;
            rect.size.height -= 44;
            self.back = [NSButton buttonWithTitle:[@"‹  返回" stringByAppendingString:self.title] target:self action:@selector(goBack:)];
            [self.back sizeToFit];
            self.back.frameOrigin = NSMakePoint(14,rect.size.height+8);
            self.back.autoresizingMask = NSViewMinYMargin;
            [self.window.contentView addSubview:self.back];
            self.settings = [self viewForRect:rect];
            [self.settings loadRequest:req];
        }
    }
    if (self.buffer.length>8192) [self.buffer setLength:0];
}
- (void)goBack:(id)sender {
    [self.settings stopLoading];
    [self.settings removeFromSuperview];
    self.settings = nil;
    [self.back removeFromSuperview];
    self.back = nil;
    self.window.title = self.title;
    self.home.hidden = !self.backend.running;
    self.message.hidden = self.backend.running;
    [self.window makeFirstResponder:self.home];
}
- (void)webView:(WKWebView *)web runOpenPanelWithParameters:(WKOpenPanelParameters *)parameters
    initiatedByFrame:(WKFrameInfo *)frame completionHandler:(void (^)(NSArray<NSURL *> *))reply {
    if (web!=self.home || !frame.mainFrame) { reply(nil); return; }
    NSOpenPanel *panel=[NSOpenPanel openPanel];
    panel.canChooseDirectories=NO;
    panel.allowsMultipleSelection=NO;
    [panel beginSheetModalForWindow:web.window completionHandler:^(NSModalResponse result){
        reply(result==NSModalResponseOK ? panel.URLs : nil);
    }];
}
- (void)webView:(WKWebView *)web decidePolicyForNavigationAction:(WKNavigationAction *)action
    decisionHandler:(void (^)(WKNavigationActionPolicy))reply {
    NSURL *url = action.request.URL;
    NSNumber *port = web==self.home ? self.homePort : self.settingsPort;
    BOOL allow = action.targetFrame.mainFrame && [url.scheme isEqual:@"http"] &&
        [url.host isEqual:@"127.0.0.1"] && [url.port isEqual:port] && [url.path isEqual:@"/"];
    if (web==self.home && action.targetFrame && !action.targetFrame.mainFrame &&
        [url.absoluteString isEqual:@"about:srcdoc"]) allow=YES;
    reply(allow ? WKNavigationActionPolicyAllow : WKNavigationActionPolicyCancel);
}
- (void)webView:(WKWebView *)web didFailProvisionalNavigation:(WKNavigation *)nav withError:(NSError *)error {
    if (error.code!=NSURLErrorCancelled && (web==self.home||web==self.settings))
        [self failure:web==self.home ? @"应用加载失败，请重新打开。" : @"设置连接失败，请返回应用后重试。"];
}
- (void)webViewWebContentProcessDidTerminate:(WKWebView *)web {
    if (web==self.home) [web reload]; else [self goBack:nil];
}
- (void)webView:(WKWebView *)web runJavaScriptConfirmPanelWithMessage:(NSString *)message
    initiatedByFrame:(WKFrameInfo *)frame completionHandler:(void (^)(BOOL))reply {
    NSAlert *a = [NSAlert new]; a.messageText = message;
    [a addButtonWithTitle:@"确定"]; [a addButtonWithTitle:@"取消"];
    [a beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse r){reply(r==NSAlertFirstButtonReturn);}];
}
- (void)webView:(WKWebView *)web runJavaScriptAlertPanelWithMessage:(NSString *)message
    initiatedByFrame:(WKFrameInfo *)frame completionHandler:(void (^)(void))reply {
    NSAlert *a = [NSAlert new]; a.messageText = message;
    [a beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse r){reply();}];
}
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)sender {return YES;}
- (void)applicationWillTerminate:(NSNotification *)note {
    self.closing = YES;
    self.events.fileHandleForReading.readabilityHandler = nil;
    if (self.backend.running) [self.backend terminate];
}
@end

int main(void) {
    @autoreleasepool {
        NSApplication *app = [NSApplication sharedApplication];
        OmniShell *delegate = [OmniShell new];
        app.delegate = delegate;
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        [app run];
    }
    return 0;
}
