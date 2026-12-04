package vn.streamdesk.remote;
public class ProductivityTimerTest {
 static int n;static void check(boolean b,String s){if(!b)throw new AssertionError(s);n++;System.out.println("PASS "+s);}
 public static void main(String[] args){
 ProductivityTimer t=new ProductivityTimer();check(t.value(0)==1500000,"focus default");
 t.toggle(1000);check(t.value(2000)==1499000,"countdown");
 t.toggle(2000);check(t.value(9000)==1499000,"pause");
 t.toggle(10000);check(t.value(11000)==1498000,"resume");
 t.preset(1000,false,0);t.toggle(0);check(t.tick(1000)&&!t.running,"completion once");check(!t.tick(2000),"no duplicate completion");
 t.toggle(3000);check(t.value(3000)==1000,"restart after completion");
 t.reset(4000);check(!t.running&&t.value(4000)==1000,"reset");
 t.preset(60000,true,5000);t.toggle(5000);check(t.value(8000)==3000,"stopwatch count up");
 t.toggle(8000);check(t.value(9000)==3000,"stopwatch pause");
 t.toggle(10000);check(t.value(11000)==4000,"stopwatch resume");
 t.reset(12000);check(t.value(12000)==0,"stopwatch reset");
 check(ProductivityTimer.format(61000).equals("00:01:01"),"format");
 check(ProductivityTimer.format(1).equals("00:00:01"),"countdown rounding");
 t.preset(Long.MAX_VALUE,false,0);check(t.duration==ProductivityTimer.MAX,"bounded");
 System.out.println(n+" ProductivityTimer checks passed");
 }
}
