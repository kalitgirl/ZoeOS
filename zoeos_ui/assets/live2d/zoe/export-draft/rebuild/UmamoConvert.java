import java.lang.reflect.*;
import java.nio.file.*;
import java.util.*;
class UmamoConvert {
 static Object singleton(String c) throws Exception { return Class.forName(c).getField("INSTANCE").get(null); }
 static Object call(Object obj,String n,Object...args) throws Exception {
  for(Method m:obj.getClass().getMethods()) if(m.getName().equals(n)&&m.getParameterCount()==args.length&&compatible(m,args)) return m.invoke(obj,args);
  throw new NoSuchMethodException(n);
 }
 static boolean compatible(Method m,Object[] a){
 Class<?>[] p=m.getParameterTypes();
 for(int i=0;i<p.length;i++){
  if(a[i]==null){if(p[i].isPrimitive()) return false;continue;}
  if(p[i].isPrimitive()){if(p[i]==boolean.class&&a[i] instanceof Boolean)continue;if(p[i]==int.class&&a[i] instanceof Integer)continue;if(p[i]==long.class&&a[i] instanceof Long)continue;return false;}
  if(!p[i].isInstance(a[i]))return false;
 }
 return true;
 }
 static Object staticCall(String c,String n,Object...args) throws Exception {
  for(Method m:Class.forName(c).getMethods()) if(m.getName().equals(n)&&m.getParameterCount()==args.length) return m.invoke(null,args);
  throw new NoSuchMethodException(n);
 }
 public static void main(String[] args) throws Exception {
  if(args.length!=4) throw new IllegalArgumentException("Usage: UmamoConvert source.moc3 source.cmo3 roundtrip.moc3 textures.tsv");
  Object mocCodec=singleton("org.umamo.format.moc3.Moc3");
  Object doc=call(mocCodec,"read",(Object)Files.readAllBytes(Path.of(args[0])));
  Object importer=singleton("org.umamo.interop.moc3.import.Moc3Import");
  Object puppet=call(importer,"fromMocDocument",doc,null,true);
  // CMO authoring stores editable rest meshes in canvas space, while its
  // keyform absolute positions stay in parent-deformer space. Use the tool's
  // public rebase API so source image placements and editing gizmos agree.
  puppet=staticCall("org.umamo.render.Moc3RestMeshKt","restMeshesToCanvasSpace",puppet);
  Object conversion=singleton("org.umamo.interop.cmo3.Cmo3Conversion");
  java.util.ArrayList<Object> pages=new java.util.ArrayList<>();
  Map<String,Integer> pageMap=new LinkedHashMap<>();
  for(String line:Files.readAllLines(Path.of(args[3]))){
   String[] row=line.split("\\t");
   byte[] png=Files.readAllBytes(Path.of(row[1]));
   java.awt.image.BufferedImage im=javax.imageio.ImageIO.read(new java.io.ByteArrayInputStream(png));
   Object page=Class.forName("org.umamo.interop.cmo3.Cmo3Conversion$AtlasPage").getConstructors()[0].newInstance(png,im.getWidth(),im.getHeight(),null);
   pageMap.put(row[0],pages.size());pages.add(page);
  }
  // Stable timestamp and obfuscation key. Umamo still creates fresh GUIDs;
  // rebuilds preserve model semantics but CMO3 byte identity is not promised.
  Object result=staticCall(conversion.getClass().getName(),"freshCmo3$default",conversion,puppet,pages,pageMap,"ExportQualification",1791244800000L,123456,null,null,192,null);
  Object model=call(result,"getModel");
  Object cmoCodec=singleton("org.umamo.format.cmo3.Cmo3");
  byte[] cmo=(byte[])call(cmoCodec,"write",model);
  Files.write(Path.of(args[1]),cmo);
  Object readModel=call(cmoCodec,"read",(Object)cmo);
  Object root=call(readModel,"getRoot");
  Object cmoImporter=singleton("org.umamo.interop.cmo3.Cmo3Import");
  Object secondPuppet=call(cmoImporter,"fromModelSource",root,true);
  Object textures=Class.forName("org.umamo.render.PuppetTextures").getConstructors()[0].newInstance(List.of(),pageMap,false);
  secondPuppet=staticCall("org.umamo.render.PuppetTexturesKt","withTexturePagesFrom",secondPuppet,textures);
  Object exporter=singleton("org.umamo.interop.moc3.export.Moc3Export");
  Object version=Class.forName("org.umamo.format.moc3.moc.MocVersion").getField("V40").get(null);
  Object pair=staticCall(exporter.getClass().getName(),"write$default",exporter,secondPuppet,version,null,null,12,null);
  byte[] remoc=(byte[])call(pair,"getFirst");
  Files.write(Path.of(args[2]),remoc);
  System.out.println("CMO3 bytes="+cmo.length+" roundtrip MOC3 bytes="+remoc.length);
  System.out.println(call(result,"getReport"));
  System.out.println(call(pair,"getSecond"));
 }
}
