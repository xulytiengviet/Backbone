//! Safe, dependency-free bindings to Backbone ABI v2.
//! The caller installs the native DLL/shared library once; no model downloads.
use std::{
    ffi::{c_char, c_int, c_void, CString, CStr},
    fmt,
    path::Path,
    ptr::{self, NonNull},
};
const ABI: u32 = 0x0002_0000;
#[derive(Clone, Copy)]
#[repr(C)]
struct RawInfo {
    kind: u32, rank: u32, dims: [u64; 8], stored_bytes: u64, logical_bytes: u64,
    name: [c_char; 96],
}
impl Default for RawInfo {
    fn default() -> Self { Self{kind:0,rank:0,dims:[0;8],stored_bytes:0,logical_bytes:0,name:[0;96]} }
}
extern "C" {
    fn bb_abi_version() -> u32;
    fn bb_model_open(path:*const c_char,out:*mut *mut c_void)->c_int;
    fn bb_model_close(model:*mut c_void);
    fn bb_model_verify(model:*mut c_void)->c_int;
    fn bb_model_count(model:*const c_void,count:*mut u32)->c_int;
    fn bb_model_entry(model:*const c_void,index:u32,out:*mut RawInfo)->c_int;
    fn bb_model_find(model:*const c_void,name:*const c_char,index:*mut u32)->c_int;
    fn bb_read_payload(model:*mut c_void,index:u32,out:*mut u8,cap:usize)->c_int;
    fn bb_tensor_load(model:*mut c_void,index:u32,out:*mut *mut c_void)->c_int;
    fn bb_tensor_close(tensor:*mut c_void);
    fn bb_tensor_info(tensor:*const c_void,out:*mut RawInfo)->c_int;
    fn bb_tensor_matvec(tensor:*const c_void,transpose:c_int,x:*const f32,nx:usize,y:*mut f32,ny:usize)->c_int;
    fn bb_tensor_gather_row(tensor:*const c_void,row:u64,out:*mut f32,count:usize)->c_int;
    fn bb_tensor_conv1d(tensor:*const c_void,x:*const f32,nx:usize,input_frames:usize,stride:usize,dilation:usize,pad:usize,y:*mut f32,ny:usize)->c_int;
}
#[derive(Debug,Clone,Copy,PartialEq,Eq)]
pub struct Error(pub i32);
impl fmt::Display for Error { fn fmt(&self,f:&mut fmt::Formatter<'_>)->fmt::Result {write!(f,"Backbone error {}",self.0)} }
impl std::error::Error for Error {}
fn result(n:i32)->Result<(),Error>{if n==0{Ok(())}else{Err(Error(n))}}
fn to_usize(v:u64)->Result<usize,Error>{usize::try_from(v).map_err(|_|Error(-5))}
#[derive(Debug,Clone)]
pub struct Entry { pub kind:u32,pub shape:Vec<u64>,pub stored_bytes:u64,pub logical_bytes:u64,pub name:String }
impl TryFrom<RawInfo> for Entry {
    type Error=Error;
    fn try_from(r:RawInfo)->Result<Self,Error>{
        if r.rank>8||r.name[95]!=0{return Err(Error(-3))}
        let name=unsafe{CStr::from_ptr(r.name.as_ptr())}.to_str().map_err(|_|Error(-3))?.to_owned();
        Ok(Self{kind:r.kind,shape:r.dims[..r.rank as usize].to_vec(),stored_bytes:r.stored_bytes,logical_bytes:r.logical_bytes,name})
    }
}
pub struct Model(NonNull<c_void>);
impl Drop for Model {fn drop(&mut self){unsafe{bb_model_close(self.0.as_ptr())}}}
impl Model {
    pub fn open(path:impl AsRef<Path>)->Result<Self,Error>{
        if unsafe{bb_abi_version()}!=ABI{return Err(Error(-3))}
        let path=CString::new(path.as_ref().to_str().ok_or(Error(-1))?).map_err(|_|Error(-1))?;
        let mut p=ptr::null_mut();
        result(unsafe{bb_model_open(path.as_ptr(),&mut p)})?;
        Ok(Self(NonNull::new(p).ok_or(Error(-2))?))
    }
    pub fn verify(&self)->Result<(),Error>{result(unsafe{bb_model_verify(self.0.as_ptr())})}
    pub fn count(&self)->Result<u32,Error>{let mut n=0;result(unsafe{bb_model_count(self.0.as_ptr(),&mut n)})?;Ok(n)}
    pub fn entry(&self,i:u32)->Result<Entry,Error>{let mut r=RawInfo::default();result(unsafe{bb_model_entry(self.0.as_ptr(),i,&mut r)})?;r.try_into()}
    pub fn find(&self,name:&str)->Result<u32,Error>{let name=CString::new(name).map_err(|_|Error(-1))?;let mut i=0;result(unsafe{bb_model_find(self.0.as_ptr(),name.as_ptr(),&mut i)})?;Ok(i)}
    pub fn payload(&self,i:u32)->Result<Vec<u8>,Error>{
        let e=self.entry(i)?;let mut b=vec![0;to_usize(e.stored_bytes)?];result(unsafe{bb_read_payload(self.0.as_ptr(),i,b.as_mut_ptr(),b.len())})?;Ok(b)
    }
    pub fn tensor(&self,i:u32)->Result<Tensor,Error>{let mut p=ptr::null_mut();result(unsafe{bb_tensor_load(self.0.as_ptr(),i,&mut p)})?;Ok(Tensor(NonNull::new(p).ok_or(Error(-2))?))}
}
/// Owns the verified packed matrix, reusable even after Model is dropped.
pub struct Tensor(NonNull<c_void>);
impl Drop for Tensor {fn drop(&mut self){unsafe{bb_tensor_close(self.0.as_ptr())}}}
impl Tensor {
    pub fn info(&self)->Result<Entry,Error>{let mut r=RawInfo::default();result(unsafe{bb_tensor_info(self.0.as_ptr(),&mut r)})?;r.try_into()}
    pub fn matvec(&self,x:&[f32],transpose:bool)->Result<Vec<f32>,Error>{
        let e=self.info()?;if e.shape.len()!=2{return Err(Error(-1))}
        let n=to_usize(e.shape[if transpose{1}else{0}])?;
        let nx=to_usize(e.shape[if transpose{0}else{1}])?;
        if x.len()!=nx{return Err(Error(-5))}
        let mut y=vec![0.0;n];result(unsafe{bb_tensor_matvec(self.0.as_ptr(),transpose as c_int,x.as_ptr(),x.len(),y.as_mut_ptr(),y.len())})?;Ok(y)
    }
    pub fn gather(&self,row:u64)->Result<Vec<f32>,Error>{
        let e=self.info()?;if e.shape.len()<2{return Err(Error(-1))}
        let n=to_usize(*e.shape.last().ok_or(Error(-3))?)?;
        let mut y=vec![0.0;n];result(unsafe{bb_tensor_gather_row(self.0.as_ptr(),row,y.as_mut_ptr(),y.len())})?;Ok(y)
    }
    pub fn conv1d(&self,x:&[f32],frames:usize,stride:usize,dilation:usize,pad:usize)->Result<Vec<f32>,Error>{
        let e=self.info()?;if e.shape.len()!=3||frames==0||stride==0||dilation==0{return Err(Error(-1))}
        let out=to_usize(e.shape[0])?;let input=to_usize(e.shape[1])?;let k=to_usize(e.shape[2])?;
        if input.checked_mul(frames)!=Some(x.len()){return Err(Error(-5))}
        let receptive=(k-1).checked_mul(dilation).and_then(|v|v.checked_add(1)).ok_or(Error(-5))?;
        let padded=pad.checked_mul(2).and_then(|v|v.checked_add(frames)).ok_or(Error(-5))?;
        if padded<receptive{return Err(Error(-5))}
        let n=(padded-receptive)/stride+1;
        let len=out.checked_mul(n).filter(|&v|v<=500_000_000).ok_or(Error(-5))?;
        let mut y=vec![0.0;len];result(unsafe{bb_tensor_conv1d(self.0.as_ptr(),x.as_ptr(),x.len(),frames,stride,dilation,pad,y.as_mut_ptr(),y.len())})?;Ok(y)
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn packed_fixture(){
        let path=std::env::var("BACKBONE_FIXTURE").expect("set BACKBONE_FIXTURE");
        let model=Model::open(path).unwrap();
        model.verify().unwrap();
        assert_eq!(model.payload(model.find("manifest.json").unwrap()).unwrap(),b"{}");
        let matrix=model.tensor(model.find("test/matrix").unwrap()).unwrap();
        assert_eq!(matrix.info().unwrap().shape,vec![3,103]);
        let row=matrix.gather(1).unwrap();
        let x=vec![1.0;103];
        let y=matrix.matvec(&x,false).unwrap();
        assert!((y[1]-row.iter().sum::<f32>()).abs()<1e-4);
        assert_eq!(matrix.matvec(&[1.0,2.0,3.0],true).unwrap().len(),103);
        let conv=model.tensor(model.find("test/conv").unwrap()).unwrap();
        assert_eq!(conv.conv1d(&[1.0;14],7,1,1,1).unwrap().len(),21);
        drop(model);assert!(matrix.gather(0).is_ok());
    }
}
