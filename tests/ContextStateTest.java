package vn.streamdesk.remote;
public class ContextStateTest {
 static int n;static void check(boolean b,String s){if(!b)throw new AssertionError(s);n++;System.out.println("PASS "+s);}
 public static void main(String[] args){
 ContextState s=new ContextState();
 check(!s.canApply("e","1",14999,0,true),"quiet period");
 check(!s.canApply("e","1",15000,0,false),"gesture or lock blocks");
 check(s.canApply("e","1",15000,0,true),"eligible context");
 s.applied("1");check(!s.canApply("e","1",30000,0,true),"no duplicate activation");
 check(s.canApply("e","2",30000,0,true),"new activation");s.applied("2");
 check(!s.canApply("e","1",45000,0,true),"lower priority not replayed");
 check(s.canApply("next","1",45000,0,true),"new server epoch");
 check(!s.canApply("next","",45000,0,true),"empty activation ignored");
 check(!s.canApply("next","2",45000,44000,true),"manual touch delays");
 System.out.println(n+" context checks passed");
 }
}
