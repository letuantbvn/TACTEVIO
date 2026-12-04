package vn.streamdesk.remote;
public class SmartDeskStateTest {
 static int n=0;static void check(boolean ok,String label){if(!ok)throw new AssertionError(label);n++;System.out.println("PASS "+label);}
 public static void main(String[] args){
 SmartDeskState s=new SmartDeskState();
 check(!s.standby(false,false,0),"standby opt-in");
 check(!s.standby(true,false,100),"offline starts grace");
 check(!s.standby(true,false,30099),"no early standby");
 check(s.standby(true,false,30100),"standby after 30s");
 s.touch(31000);check(!s.standby(true,false,31000),"touch wakes");
 check(s.standby(true,false,61000),"new grace expires");
 check(!s.standby(true,true,62000),"online restores");
 check(!s.standby(true,false,63000),"new disconnect grace");
 check(s.battery(80,true,30,50,80)==2,"upper reminder");
 check(s.battery(85,true,31,50,80)==0,"dedup high");
 check(s.battery(85,true,40,50,80)==3,"hot overrides charge");
 check(s.battery(85,true,41,50,80)==0,"dedup hot");
 check(s.battery(60,false,30,50,80)==0,"reset normal");
 check(s.battery(50,false,30,50,80)==1,"low reminder");
 check(s.battery(49,false,Double.NaN,50,80)==0,"missing temp dedup");
 System.out.println(n+" SmartDesk state tests passed");
 }
}
