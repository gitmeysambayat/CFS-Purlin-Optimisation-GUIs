% Run original CUFSM (cufsm-git, MIT) as reference: conventional + pure G/D/L cFSM + classification
addpath(genpath('/home/user/ext/cufsm-git/analysis'));
addpath(genpath('/home/user/ext/cufsm-git/helpers'));
names = strsplit(getenv('CASES'),',');
for k = 1:numel(names)
  nm = names{k};
  S = load(['/home/user/octref/' nm '_in.mat']);
  node = S.node; elem = S.elem; prop = S.prop; lengths = S.lengths;
  m_all = cell(1, numel(lengths)); for i=1:numel(lengths) m_all{i} = 1; end
  springs = 0; constraints = 0;
  [elprop,m_node,m_elem,node_prop,nmno,ncno,nsno,ndm,nlm,DOFperm]=base_properties(node,elem);
  ngm = 4; nom = 2*(length(node(:,1))-1);
  out = struct();
  modes = {'conv','G','D','L'};
  for q = 1:4
    GBTcon.glob = zeros(1,ngm); GBTcon.dist = zeros(1,ndm); GBTcon.local = zeros(1,nlm); GBTcon.other = zeros(1,nom);
    if q==2 GBTcon.glob(:)=1; end
    if q==3 GBTcon.dist(:)=1; end
    if q==4 GBTcon.local(:)=1; end
    GBTcon.ospace=1; GBTcon.orth=1; GBTcon.couple=1; GBTcon.norm=1;
    [curve,shapes] = stripmain(prop,node,elem,lengths,springs,constraints,GBTcon,'S-S',m_all,3,0);
    lf = zeros(numel(lengths),1);
    for i=1:numel(lengths) lf(i) = curve{i}(1,2); end
    out.(modes{q}) = lf;
    if q==1 conv_shapes = shapes; end
  end
  GBTcon.glob = ones(1,ngm); GBTcon.dist = ones(1,ndm); GBTcon.local = ones(1,nlm); GBTcon.other = ones(1,nom);
  GBTcon.ospace=1; GBTcon.orth=1; GBTcon.couple=1; GBTcon.norm=1;
  clas = classify(prop,node,elem,lengths,conv_shapes,GBTcon,'S-S',m_all);
  C = zeros(numel(lengths),4);
  for i=1:numel(lengths) C(i,:) = clas{i}(1,1:4); end
  out.clas = C; out.ndm = ndm; out.nlm = nlm;
  save('-v7', ['/home/user/octref/' nm '_cufsm.mat'], '-struct', 'out');
  disp(['done ' nm]);
end
