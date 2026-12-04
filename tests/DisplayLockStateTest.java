package vn.streamdesk.remote;

public final class DisplayLockStateTest {
    static int total=0;
    static void check(boolean value,String name){if(!value)throw new AssertionError(name);total++;System.out.println("PASS "+name);}
    public static void main(String[] args){
        DisplayLockState s=new DisplayLockState(1000);
        check(s.delay==30&&s.clean&&s.remember&&!s.locked,"default options and initial unlocked state");
        check(!s.shouldAutoLock(30999,true),"auto lock not early");
        check(s.shouldAutoLock(31000,true),"auto lock exactly 30 seconds");
        check(!s.shouldAutoLock(31000,false),"no auto lock while gesture or popup active");
        s.touch(30000);check(!s.shouldAutoLock(31000,true),"touch resets idle timer");
        s.setLocked(true,60000);check(!s.allowControls()&&s.hideNavigation(),"locked blocks controls, clean mode hides navigation");
        check(!s.shouldAutoLock(90000,true),"already locked");
        check(!s.beginHold(61000,false,true),"outside unlock target ignored");
        check(!s.finishHold(64000),"outside hold cannot unlock");
        check(!s.beginHold(64000,true,false),"multi-touch ignored");
        check(s.beginHold(65000,true,true),"single-finger unlock hold begins");
        check(!s.finishHold(66999)&&s.locked,"short hold cannot unlock");
        check(s.finishHold(67000)&&s.allowControls()&&!s.hideNavigation(),"two-second hold unlocks");
        check(!s.shouldAutoLock(96999,true)&&s.shouldAutoLock(97000,true),"unlock restarts idle countdown");
        s.setLocked(true,97000);s.beginHold(98000,true,true);s.cancelHold();
        check(!s.finishHold(101000)&&s.locked,"cancelled hold cannot unlock");
        s.beginHold(102000,true,true);s.setLocked(true,102100);
        check(!s.finishHold(105000),"state change cancels pending hold");
        s.clean=false;check(!s.hideNavigation()&&!s.allowControls(),"clean off retains navigation but blocks controls");
        s.setLocked(false,105000);s.delay=0;check(!s.shouldAutoLock(999999,true),"auto lock off");
        for(int v:new int[]{0,15,30,60,300})check(DisplayLockState.validDelay(v)==v,"valid delay "+v);
        check(DisplayLockState.validDelay(-1)==30&&DisplayLockState.validDelay(999)==30,"invalid delay falls back to default");
        check(DisplayLockState.findPage("Music",new String[]{"Music","Overview"},1)==0,"restore page by name after reorder");
        check(DisplayLockState.findPage("Missing",new String[]{"Overview"},3)==0,"removed page clamps to valid fallback");
        check(DisplayLockState.findPage("",new String[]{"Overview","Music"},1)==1,"manual fallback when no stored name");
        check(DisplayLockState.findPage("Music",new String[]{},9)==0,"empty layout safe");
        System.out.println("ALL "+total+" STATE TESTS PASSED");
    }
}
