package vn.streamdesk.remote;
public class StackStateTest {
 static int n;
 static void check(boolean x,String s){if(!x)throw new AssertionError(s);n++;System.out.println("PASS "+s);}
 public static void main(String[] args){
 StackState s=new StackState(4,15,2,1000);
 check(s.index==2,"restore valid index");check(!s.due(15999,0,false),"no early rotation");
 check(s.due(16000,0,false),"due at interval");check(!s.due(16000,15000,false),"touch postpones");
 check(!s.due(16000,0,true),"active gesture pauses");s.step(1,16000);check(s.index==3,"next");s.step(1,17000);check(s.index==0,"wrap");
 s.step(-1,18000);check(s.index==3,"previous wraps");check(!s.due(32999,0,false),"manual resets timer");
 check(!new StackState(2,0,99,0).due(999999,0,false),"manual only");
 check(new StackState(2,4,99,0).index==0,"bad index reset");check(new StackState(2,4,0,0).interval==0,"bad interval reset");
 System.out.println(n+" StackState checks passed");
 }
}
