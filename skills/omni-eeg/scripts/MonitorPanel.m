// Local, non-activating AppKit panel. No network or access to conversation data.
#import <Cocoa/Cocoa.h>
#import <CoreGraphics/CoreGraphics.h>

static void sendLine(NSString *s) {
    fprintf(stdout,"%s\n",s.UTF8String);
    fflush(stdout);
}
static BOOL locked(void) {
    NSDictionary *info=CFBridgingRelease(CGSessionCopyCurrentDictionary());
    return !info || [info[@"CGSSessionScreenIsLocked"] boolValue] || ![info[@"kCGSSessionOnConsoleKey"] boolValue];
}
@interface Controller : NSObject <NSApplicationDelegate>
@property(strong) NSStatusItem *item;
@property(strong) NSPanel *card;
@property(strong) NSButton *later;
@property(strong) NSTextField *hint;
@property(strong) NSMenuItem *delay;
@property(strong) NSMenuItem *status;
@property BOOL wasLocked;
@end

@implementation Controller
- (NSTextField*)label:(NSString*)text y:(CGFloat)y size:(CGFloat)size bold:(BOOL)bold {
    NSTextField *t=[NSTextField wrappingLabelWithString:text];
    t.frame=NSMakeRect(20,y,328,42);
    t.font=[NSFont systemFontOfSize:size weight:bold?NSFontWeightSemibold:NSFontWeightRegular];
    [self.card.contentView addSubview:t];
    return t;
}
- (void)action:(id)sender {
    [self.card orderOut:nil];
    sendLine(@[@"dismiss",@"later",@"stop"][[sender tag]]);
}
- (void)receive:(NSString*)s {
    if ([s isEqual:@"quit"]) { [NSApp terminate:nil]; return; }
    if ([s isEqual:@"hide"]) [self.card orderOut:nil];
    if ([s hasPrefix:@"state "]) self.status.title=[s substringFromIndex:6];
    if ([s hasPrefix:@"delay "]) {
        NSString *name=[s substringFromIndex:6];
        self.delay.title=name; self.later.title=name;
    }
    if ([s hasPrefix:@"show "]) {
        if (locked()) { sendLine(@"locked"); return; }
        self.hint.stringValue=[s substringFromIndex:5];
        NSRect v=NSScreen.mainScreen.visibleFrame;
        [self.card setFrameOrigin:NSMakePoint(NSMaxX(v)-self.card.frame.size.width-18, NSMaxY(v)-self.card.frame.size.height-18)];
        [self.card orderFrontRegardless];
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW,200*NSEC_PER_MSEC),dispatch_get_main_queue(),^{
            if (locked()) { [self.card orderOut:nil]; sendLine(@"locked"); return; }
            sendLine((self.card.visible && (self.card.occlusionState & NSWindowOcclusionStateVisible))?@"visible":@"hidden");
        });
    }
}
- (void)applicationDidFinishLaunching:(NSNotification*)note {
    self.item=[[NSStatusBar systemStatusBar] statusItemWithLength:NSVariableStatusItemLength];
    self.item.button.title=@"全域";
    NSImage *image=[NSImage imageWithSystemSymbolName:@"waveform.path.ecg" accessibilityDescription:@"休息提醒"];
    self.item.button.image=image; self.item.button.imagePosition=NSImageLeading;
    NSMenu *menu=[NSMenu new];
    self.status=[menu addItemWithTitle:@"全域 · 正在启动" action:nil keyEquivalent:@""];
    [menu addItem:NSMenuItem.separatorItem];
    self.delay=[menu addItemWithTitle:@"稍后提醒" action:@selector(action:) keyEquivalent:@""];
    self.delay.target=self; self.delay.tag=1;
    NSMenuItem *stop=[menu addItemWithTitle:@"停止监测并退出" action:@selector(action:) keyEquivalent:@""];
    stop.target=self; stop.tag=2;
    self.item.menu=menu;
    self.card=[[NSPanel alloc] initWithContentRect:NSMakeRect(0,0,368,168)
        styleMask:NSWindowStyleMaskNonactivatingPanel|NSWindowStyleMaskBorderless backing:NSBackingStoreBuffered defer:NO];
    self.card.releasedWhenClosed=NO; self.card.opaque=NO; self.card.backgroundColor=NSColor.clearColor;
    self.card.hidesOnDeactivate=NO; self.card.hasShadow=YES;
    self.card.level=NSPopUpMenuWindowLevel;
    self.card.collectionBehavior=NSWindowCollectionBehaviorCanJoinAllSpaces|NSWindowCollectionBehaviorFullScreenAuxiliary|NSWindowCollectionBehaviorTransient;
    NSView *box=[[NSView alloc] initWithFrame:self.card.contentView.bounds];
    box.wantsLayer=YES; box.layer.cornerRadius=16; box.layer.masksToBounds=YES;
    box.layer.backgroundColor=[NSColor colorWithRed:.955 green:.982 blue:.975 alpha:1].CGColor;
    self.card.contentView=box;
    [self label:@"全域脑电   /   休息提醒" y:110 size:13 bold:YES].textColor=[NSColor colorWithRed:.03 green:.39 blue:.31 alpha:1];
    self.hint=[self label:@"" y:62 size:15 bold:YES]; self.hint.textColor=NSColor.blackColor;
    for(int i=0;i<2;i++){
        NSButton *b=[NSButton buttonWithTitle:i?@"稍后提醒":@"知道了" target:self action:@selector(action:)];
        b.tag=i; b.frame=NSMakeRect(i?158:12,14,i?198:136,34);
        if(i){ self.later=b; b.bezelColor=NSColor.systemTealColor; }
        [box addSubview:b];
    }
    self.wasLocked=locked();
    sendLine(self.wasLocked?@"locked":@"ready");
    [NSTimer scheduledTimerWithTimeInterval:.5 repeats:YES block:^(NSTimer *timer){
        BOOL now=locked();
        if(now!=self.wasLocked){
            self.wasLocked=now;
            if(now) [self.card orderOut:nil];
            sendLine(now?@"locked":@"ready");
        }
    }];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY,0),^{
        char buf[2048];
        while(fgets(buf,sizeof(buf),stdin)){
            @autoreleasepool {
                NSString *s=[[NSString stringWithUTF8String:buf] stringByTrimmingCharactersInSet:NSCharacterSet.newlineCharacterSet];
                dispatch_async(dispatch_get_main_queue(),^{ [self receive:s]; });
            }
        }
        dispatch_async(dispatch_get_main_queue(),^{[NSApp terminate:nil];});
    });
}
@end
int main(void){
    @autoreleasepool {
        NSApplication *app=NSApplication.sharedApplication;
        [app setActivationPolicy:NSApplicationActivationPolicyAccessory];
        Controller *controller=[Controller new]; app.delegate=controller; [app run];
    }
    return 0;
}
