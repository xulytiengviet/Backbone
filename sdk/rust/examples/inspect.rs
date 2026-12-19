use backbone::Model;
fn main()->Result<(),Box<dyn std::error::Error>>{
    let path=std::env::args().nth(1).ok_or("usage: inspect model.bbm")?;
    let model=Model::open(path)?;model.verify()?;
    for i in 0..model.count()? {let e=model.entry(i)?;println!("{} {:?} {} bytes",e.name,e.shape,e.stored_bytes);}
    Ok(())
}
