package vn.streamdesk.remote;

/** Pure battery/standby decisions. No charging control. */
final class SmartDeskState {
    static final int LOW=50,HIGH=80;
    static final long GRACE=30000;
    long offlineSince=-1; boolean standby=false;
    int lastAlert=0;
    boolean standby(boolean enabled,boolean online,long now){
        if(!enabled||online){offlineSince=-1;standby=false;return false;}
        if(offlineSince<0)offlineSince=now;
        standby=now-offlineSince>=GRACE;return standby;
    }
    void touch(long now){offlineSince=now;standby=false;}
    int battery(int level,boolean charging,double temp,int low,int high){
        int next=!Double.isNaN(temp)&&!Double.isInfinite(temp)&&temp>=40?3:charging&&level>=high?2:!charging&&level<=low?1:0;
        if(next==lastAlert)return 0;lastAlert=next;return next;
    }
}
