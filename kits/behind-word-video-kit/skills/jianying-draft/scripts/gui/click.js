ObjC.import('CoreGraphics');
function run(argv){
  var x=+argv[0], y=+argv[1], n=+(argv[2]||1);
  var p=$.CGPointMake(x,y);
  var mv=$.CGEventCreateMouseEvent(null,$.kCGEventMouseMoved,p,0); $.CGEventPost($.kCGHIDEventTap,mv);
  delay(0.15);
  for (var i=1;i<=n;i++){
    var d=$.CGEventCreateMouseEvent(null,$.kCGEventLeftMouseDown,p,0);
    $.CGEventSetIntegerValueField(d,$.kCGMouseEventClickState,i);
    $.CGEventPost($.kCGHIDEventTap,d);
    var u=$.CGEventCreateMouseEvent(null,$.kCGEventLeftMouseUp,p,0);
    $.CGEventSetIntegerValueField(u,$.kCGMouseEventClickState,i);
    $.CGEventPost($.kCGHIDEventTap,u);
    delay(0.08);
  }
}
