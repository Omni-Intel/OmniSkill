// Local desktop shell for an app using the shared Omni Runtime. No browser or JS bridge.
#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>

#import <CommonCrypto/CommonDigest.h>

static NSString *Digest(NSData *data) {
    if (!data || data.length>UINT32_MAX) return nil;
    unsigned char bytes[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(data.bytes,(CC_LONG)data.length,bytes);
    NSMutableString *result=[NSMutableString string];
    for (unsigned n=0;n<sizeof(bytes);n++) [result appendFormat:@"%02x",bytes[n]];
    return result;
}
static BOOL KnownFramework(NSString *base) {
    NSFileManager *fm=NSFileManager.defaultManager;
    NSDirectoryEnumerator *walk=[fm enumeratorAtPath:base];
    NSMutableArray *lines=[NSMutableArray array];
    NSString *nul=[NSString stringWithCharacters:(unichar[]){0} length:1];
    for (NSString *rel in walk) {
        @autoreleasepool {
            NSString *path=[base stringByAppendingPathComponent:rel];
            NSString *type=walk.fileAttributes[NSFileType];
            NSString *value;
            if ([type isEqual:NSFileTypeDirectory]) {
                if ([rel isEqual:@"Resources/English.lproj/Documentation"] ||
                    [rel isEqual:@"lib/python3.12/site-packages"] || [rel.lastPathComponent isEqual:@"__pycache__"])
                    [walk skipDescendants];
                continue;
            }
            if ([type isEqual:NSFileTypeSymbolicLink]) {
                NSString *link=[fm destinationOfSymbolicLinkAtPath:path error:nil];
                if (!link) return NO;
                if ([rel isEqual:@"share/doc/python3.12/html"] && [link isEqual:@"../../../Resources/English.lproj/Documentation"]) continue;
                value=[@"link:" stringByAppendingString:link];
            } else if ([type isEqual:NSFileTypeRegular]) {
                if ([rel isEqual:@"bin/pip3"] || [rel isEqual:@"bin/pip3.12"]) continue;
                value=Digest([NSData dataWithContentsOfFile:path options:NSDataReadingMappedIfSafe error:nil]);
            } else return NO;
            if (!value) return NO;
            [lines addObject:[NSString stringWithFormat:@"%@%@%@%@",rel,nul,value,nul]];
        }
    }
    [lines sortUsingComparator:^NSComparisonResult(NSString *a,NSString *b){
        int n=strcmp(a.UTF8String,b.UTF8String);
        return n<0 ? NSOrderedAscending : n>0 ? NSOrderedDescending : NSOrderedSame;
    }];
    return [Digest([[lines componentsJoinedByString:@""] dataUsingEncoding:NSUTF8StringEncoding])
        isEqual:@"1e463683d9e3fb168ec15a1d33a4643462bcb9942097fd5b779dec391ffd49e1"];
}
static BOOL VerifyTool(NSString *tool,NSArray *args) {
    NSTask *task=[NSTask new];
    task.executableURL=[NSURL fileURLWithPath:tool];
    task.arguments=args; task.environment=@{@"PATH":@"/usr/bin:/bin"};
    task.standardInput=task.standardOutput=task.standardError=NSFileHandle.fileHandleWithNullDevice;
    dispatch_semaphore_t done=dispatch_semaphore_create(0);
    task.terminationHandler=^(NSTask *unused){dispatch_semaphore_signal(done);};
    if (![task launchAndReturnError:nil]) return NO;
    if (dispatch_semaphore_wait(done,dispatch_time(DISPATCH_TIME_NOW,40*NSEC_PER_SEC))) {
        if (task.running) [task terminate];
        return NO;
    }
    return task.terminationStatus==0;
}
static BOOL PSF(NSString *path,NSString *identity) {
    NSString *rule=[NSString stringWithFormat:@"-R=anchor apple generic and certificate leaf[subject.OU] = \"BMM5U3QVKW\" and identifier \"%@\" and notarized",identity];
    return [path.stringByResolvingSymlinksInPath isEqual:path] &&
        VerifyTool(@"/usr/bin/codesign",@[@"--verify",@"--strict",@"--all-architectures",rule,path]);
}
static NSString *VerifiedPython(void) {
    for (NSString *candidate in @[@"/usr/local/bin/python3",@"/opt/homebrew/bin/python3",@"/usr/bin/python3",
         @"/usr/local/bin/python3.12",@"/opt/homebrew/bin/python3.12",@"/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12"]) {
        NSString *path=candidate.stringByResolvingSymlinksInPath;
        if (![path hasSuffix:@"/bin/python3.12"] || !PSF(path,@"python3")) continue;
        NSString *dir=path.stringByDeletingLastPathComponent.stringByDeletingLastPathComponent;
        NSString *app=[dir stringByAppendingPathComponent:@"Resources/Python.app"];
        if (!PSF(app,@"org.python.python")) continue;
        if (!KnownFramework(dir) && !PSF([dir stringByAppendingPathComponent:@"Python"],@"org.python.python")) continue;
        if (VerifyTool(@"/usr/sbin/spctl",@[@"--assess",@"--type",@"execute",app])) return path;
    }
    return nil;
}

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

    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0), ^{
        NSString *python=VerifiedPython();
        dispatch_async(dispatch_get_main_queue(), ^{
            if (self.closing) return;
            if (python) [self startBackend:python];
            else [self failure:@"未找到可验证的 Apple 芯片版 Python 3.12。请检查当前版本与签名。不会下载或修改 Python。"];
        });
    });
}
- (void)startBackend:(NSString *)python {
    NSURL *root = NSBundle.mainBundle.resourceURL;
    self.backend = [NSTask new];
    self.backend.currentDirectoryURL = root;
    self.backend.executableURL = [NSURL fileURLWithPath:python];
    self.backend.arguments = @[@"-ISB",@"-X",@"utf8",@"-X",@"pycache_prefix=/dev/null",@"Start.py",@"--port",@"0",@"--no-browser"];
    self.backend.environment = @{@"PATH":@"/usr/bin:/bin",@"HOME":NSHomeDirectory(),@"TMPDIR":NSTemporaryDirectory(),@"OMNI_MAC_WEBVIEW":@"1"};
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
            if (!weakSelf.closing) [weakSelf failure:task.terminationStatus==24 ?
                @"无法验证共享设备组件，请检查已安装的版本和权限。" : task.terminationStatus==21 ?
                @"此应用需要 Apple 芯片版 Python 3.12。请检查现有环境。" :
                @"本机服务已停止，请退出后重新打开应用。"];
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
