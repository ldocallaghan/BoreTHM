"""Typed hydraulic programme and strict data-only site-file parsing."""
from dataclasses import dataclass, fields, replace
import math

from borethm import well_geometry as wg
from borethm.hydraulic_losses import DownholeTool, HydraulicJoint, LocalLoss, ReferenceToolLoss, SurfaceLoss, PSI, GPM, PPG
from borethm import physics as _physics

REFERENCE = 'wu2025-with-hydraulic-allowances'
_DEFAULT = object()


@dataclass(frozen=True)
class HydraulicProgramme:
    """Hydraulic mode, surface layout and reference or custom string.

    Python lengths are metres and losses use SI. reference_programme()
    selects the documented built-in allowances, including surface case 5.
    A custom string must explicitly supply its own tool curves. Optional
    hole intervals otherwise retain the reference well's casing scenario.

    physics is 'v1.8.0' (which None also selects) or 'v1.7.0'. annulus_model,
    friction, roughness and joint_transition override its rows. transitions
    names the changes between sections; 'gradual' applies to joints as well.
    Under v1.8.0 the reference programme declares a 6.75-in MWD pulser
    allowance; bha_tools adds or replaces named tools in its collar section.
    """
    hydraulics_model: str = 'v1.6.0'
    reference: str | None = REFERENCE
    segments: tuple = ()
    hole: tuple = ()
    surface: SurfaceLoss | None = None
    transitions: str = 'abrupt'
    joints: bool = True
    tools: bool = True
    joint_restriction_length: float = 29*wg.INCH
    hwdp_restriction_length: float = 48*wg.INCH
    physics: str | None = None
    annulus_model: str | None = None
    friction: str | None = None
    roughness: float | None = None
    joint_transition: str | None = None
    taper_angle_deg: float | None = None
    bha_tools: tuple = ()
    annulus_rotation: str | None = None
    rotary_rpm: float = 0.0

    def __post_init__(self):
        for name in ('joints','tools'):
            if type(getattr(self,name)) is not bool:
                raise ValueError(f'programme.{name} must be a boolean')
        if not all(isinstance(s,wg.StringSegment) for s in self.segments) or not all(isinstance(h,wg.HoleInterval) for h in self.hole):
            raise TypeError('programme segments and hole must contain typed geometry records')
        if self.hydraulics_model not in ('v1.5.0','v1.6.0'):
            raise ValueError('programme.hydraulics_model must be v1.5.0 or v1.6.0')
        if self.physics is not None:
            _physics.check(self.physics)
        if self.annulus_rotation is not None:
            from borethm import annulus_rotation as _rotation
            _rotation.check(self.annulus_rotation,self.rotary_rpm)
        elif isinstance(self.rotary_rpm,bool) or not isinstance(self.rotary_rpm,(int,float)) or self.rotary_rpm!=0:
            raise ValueError('programme.rotary_rpm needs programme.annulus_rotation')
        if not all(isinstance(t,DownholeTool) for t in self.bha_tools):
            raise TypeError('programme.bha_tools must contain DownholeTool records')
        if self.reference not in (None,REFERENCE):
            raise ValueError('unknown programme.reference')
        if bool(self.segments)==bool(self.reference):
            raise ValueError('programme requires either a reference or custom segments')
        if self.transitions not in ('abrupt','gradual'):
            raise ValueError('programme.transitions must be abrupt or gradual')
        if self.surface is not None and not isinstance(self.surface,SurfaceLoss):
            raise TypeError('programme.surface must be SurfaceLoss or None')
        if self.hydraulics_model=='v1.5.0' and (self.surface is not None or self.transitions!='abrupt' or self.reference and (self.joints or self.tools)):
            raise ValueError('legacy programme rejects new losses; disable reference joints/tools and surface')
        for name in ('joint_restriction_length','hwdp_restriction_length'):
            value=getattr(self,name)
            if isinstance(value,bool) or not math.isfinite(value) or value<0:
                raise ValueError(f'programme.{name} must be non-negative and finite')

    @classmethod
    def reference_programme(cls,hydraulics_model='v1.6.0',surface=_DEFAULT,**kwargs):
        if surface is _DEFAULT:
            surface=SurfaceLoss.api_case(5) if hydraulics_model=='v1.6.0' else None
        if hydraulics_model=='v1.5.0':
            kwargs.setdefault('joints',False)
            kwargs.setdefault('tools',False)
        return cls(hydraulics_model=hydraulics_model,surface=surface,**kwargs)

    def geometry(self,depth,pipe,survey=None,shoes=wg.WU_SHOES):
        def reference_hole():
            # A shallow programme can end inside a casing. Keep only the
            # intervals actually reached, with no reversed open-hole tail.
            intervals=wg.wu2025_hole(max(depth,shoes[-1]),shoes)
            return tuple(replace(h,md_bottom=min(h.md_bottom,depth)) for h in intervals if h.md_top<depth)
        if self.segments:
            if not math.isclose(sum(s.length for s in self.segments),depth,abs_tol=1e-6,rel_tol=0):
                raise ValueError('custom programme segment lengths must sum to the circulation depth')
            return wg.WellGeometry(self.segments,self.hole or reference_hole(),survey)
        if self.hydraulics_model=='v1.5.0':
            return wg.wu2025_well(depth,pipe,survey,shoes)
        settings=_physics.resolve(self.physics,hydraulics_model=self.hydraulics_model)
        modern=settings['tool_defaults']
        if self.joints:
            transferred=pipe.name in (wg.DUAL_WALL.name,wg.VACUUM_INSULATED.name)
            # Under v1.8.0 the joint default follows its kind. 'gradual' and
            # joint_transition are explicit choices.
            ordinary=self.joint_transition or (None if modern and self.transitions!='gradual' else self.transitions)
            joint=HydraulicJoint(7*wg.INCH,2*pipe.r_bore if transferred else 4*wg.INCH,
                self.joint_restriction_length,2378*0.3048/75,ordinary,
                'NOV GPDS/EIS catalogue; 29-in effective length and 16B tally pitch assumed; '+
                ('external envelope transferred; joint bore equals body bore' if transferred else 'reference connection scenario'),
                self.taper_angle_deg,'insulated' if transferred else 'ordinary')
            pipe=replace(pipe,hydraulic_joint=joint)
            hw=replace(wg.WU_HWDP,hydraulic_joint=HydraulicJoint(7.25*wg.INCH,3.25*wg.INCH,
                self.hwdp_restriction_length,31*.3048,self.transitions if not modern or self.transitions=='gradual' else None,
                'Workstrings 91005000020000, 1 Aug 2025; 48-in effective length assumed',None,'heavy-weight'))
        else:
            hw=wg.WU_HWDP
        lower=wg.WU_L_HWDP+wg.WU_L_COLLAR+wg.WU_L_BIT
        if depth<=lower:
            raise ValueError('reference programme depth must exceed the fixed lower assembly length')
        pulser=wg.PipeType('reference MWD pulser',(wg.Layer(3.38*wg.INCH/2,7*wg.INCH/2,wg.K_STEEL),),
                           source='xBolt G2-L Rev 7, p2')
        collar=wg.PipeType('reference MWD collar',(wg.Layer(3.25*wg.INCH/2,6.75*wg.INCH/2,wg.K_STEEL),),
                           source='xBolt G2-L Rev 7, p2')
        tool=ReferenceToolLoss((1000/PPG)*500**2/30000*PSI,500*GPM,1000.,'total_internal',2,
            'xBolt G2-L Rev 7 p2, 6.75-in mud-pulse allowance; not verified field hardware',
            (0.,750*GPM),165.) if self.tools and not modern else None
        named=()
        extra=tuple(t for t in self.bha_tools if t.tool_class!='mwd_pulser' or not modern or not self.tools)
        if self.tools and modern:
            supplied=[t for t in self.bha_tools if t.tool_class=='mwd_pulser']
            base=supplied[0] if supplied else DownholeTool('mwd_pulser',6.75)
            named=(replace(base,basis='total_internal',span_segments=2),)
        string=(wg.StringSegment(depth-lower,pipe),wg.StringSegment(wg.WU_L_HWDP,hw),
                wg.StringSegment(132.075968,wg.WU_COLLAR),wg.StringSegment(1.780032,pulser,tool_loss=tool,tools=named),
                wg.StringSegment(9.144,collar,tools=extra),wg.StringSegment(wg.WU_L_BIT,wg.WU_COLLAR))
        return wg.WellGeometry(string,self.hole or reference_hole(),survey)


def _keys(value,allowed,key):
    if not isinstance(value,dict):
        raise ValueError(f'{key}: expected a table')
    extra=set(value)-set(allowed)
    if extra:
        raise ValueError(f'{key}.{sorted(extra)[0]}: unknown key')


def _record(cls,value,key):
    _keys(value,{f.name for f in fields(cls)},key)
    numeric={f.name for f in fields(cls)}-{'source','transition','basis','flow_range','kind','tool_class'}
    for name,item in value.items():
        if name in numeric and (isinstance(item,bool) or not isinstance(item,(int,float)) or not math.isfinite(item)):
            raise ValueError(f'{key}.{name}: expected a finite number')
        if name in ('source','transition','basis','kind','tool_class') and not isinstance(item,str):
            raise ValueError(f'{key}.{name}: expected text')
    try:
        return cls(**value)
    except (TypeError,ValueError) as error:
        raise ValueError(f'{key}: {error}') from None


def _tools(value,key):
    """Named tools from TOML: figures in psi, US gal/min and lbm/galUS, as a sheet prints them."""
    if not isinstance(value,list):
        raise ValueError(f'{key}: expected an array of tables')
    tools=[]
    for i,item in enumerate(value):
        name=f'{key}[{i}]'
        _keys(item,{'tool_class','collar_in','dp_ref_psi','flow_ref_gpm','density_ref_ppg','exponent','differential_psi','source'},name)
        record={k:item[k] for k in ('tool_class','collar_in','exponent','source') if k in item}
        for source,target,scale in (('dp_ref_psi','dp_ref',PSI),('flow_ref_gpm','flow_ref',GPM),
                                    ('density_ref_ppg','density_ref',PPG),('differential_psi','differential',PSI)):
            if source in item:
                if isinstance(item[source],bool) or not isinstance(item[source],(int,float)) or not math.isfinite(item[source]):
                    raise ValueError(f'{name}.{source}: expected a finite number')
                record[target]=item[source]*scale
        tools.append(_record(DownholeTool,record,name))
    return tuple(tools)


# The model's named pipe types, which a site file's programme segment may name.
NAMED_PIPES={pipe.name:pipe for pipe in (wg.TK_DRAKON,wg.INTERNALLY_COATED,wg.EXTERNALLY_COATED,
                                         wg.CONVENTIONAL,wg.DUAL_WALL,wg.VACUUM_INSULATED)}
# Keys that describe a pipe's wall, which a named pipe already gives.
WALL_KEYS=('name','bore_diameter','outer_diameter','conductivity','joint_fraction','source')


def _named_pipe(segment,joint):
    """The model's named pipe type for a segment's pipe key, with any
    hydraulic joint the segment gives."""
    clash=[k for k in WALL_KEYS if k in segment]
    if clash:
        raise ValueError(f'pipe names a built-in pipe type, which gives its own wall; remove {", ".join(clash)}')
    name=segment['pipe']
    if name not in NAMED_PIPES:
        raise ValueError(f'unknown pipe {name!r}; choose from '+', '.join(repr(n) for n in NAMED_PIPES))
    pipe=NAMED_PIPES[name]
    return pipe if joint is None else replace(pipe,hydraulic_joint=joint)


# The commented [programme] example in starter site files.
TEMPLATE='''
# Hydraulic programme: optional. Without it the evaluator uses its
# reference string and casing scenario. A custom string lists its segments
# from surface to bit; their lengths must add up to the target depth.
# Each segment gives either pipe, naming one of the model's pipe types
# ("TK-Drakon coated", "internally coated", "externally coated",
# "conventional", "dual-wall" or "vacuum-insulated (sensitivity)"), or a
# single wall layer through bore_diameter and outer_diameter [m] and
# conductivity [W/(m K)], with an optional name and source. pipe cannot be
# combined with those keys. A segment may also give hydraulic_joint,
# local_loss, tool_loss and tools. Without hole intervals the reference
# casing scenario applies. The example's lengths add up to 10,700 m.
# [programme]
# [[programme.segments]]
# length = 1000.0
# pipe = "vacuum-insulated (sensitivity)"
# [[programme.segments]]
# length = 9233.2
# pipe = "TK-Drakon coated"
# [[programme.segments]]
# length = 466.8
# name = "drill collar"
# bore_diameter = 0.0714
# outer_diameter = 0.1714
# conductivity = 45.0
'''


def programme_from_dict(value):
    """Parse the optional programme TOML table; unknown nested keys fail."""
    allowed={f.name for f in fields(HydraulicProgramme)}
    _keys(value,allowed,'programme')
    values=dict(value)
    if 'surface' in values:
        s=values['surface']
        _keys(s,{'case','coefficient','enabled','source'},'programme.surface')
        if sum(k in s for k in ('case','coefficient','enabled'))!=1:
            raise ValueError('programme.surface: choose exactly one of case, coefficient, enabled=false')
        if 'enabled' in s:
            if s['enabled'] is not False:
                raise ValueError('programme.surface.enabled must be false')
            values['surface']=None
        elif 'case' in s:
            values['surface']=SurfaceLoss.api_case(s['case'])
        else:
            values['surface']=SurfaceLoss.coefficient(s['coefficient'],s.get('source','site-supplied surface coefficient'))
    for name in ('joints','tools'):
        if name in values and type(values[name]) is not bool:
            raise ValueError(f'programme.{name}: expected a boolean')
    for name in ('physics','annulus_model','friction','joint_transition','annulus_rotation'):
        if name in values and not isinstance(values[name],str):
            raise ValueError(f'programme.{name}: expected text')
    for name in ('roughness','taper_angle_deg','rotary_rpm'):
        if name in values and (isinstance(values[name],bool) or not isinstance(values[name],(int,float)) or not math.isfinite(values[name])):
            raise ValueError(f'programme.{name}: expected a finite number')
    if 'bha_tools' in values:
        values['bha_tools']=_tools(values['bha_tools'],'programme.bha_tools')
    if 'segments' in values:
        if 'reference' in values:
            raise ValueError('programme: reference and segments are mutually exclusive')
        if not isinstance(values['segments'],list) or not values['segments']:
            raise ValueError('programme.segments: expected a non-empty array of tables')
        segments=[]
        for i,s in enumerate(values['segments']):
            key=f'programme.segments[{i}]'
            _keys(s,{'length','name','bore_diameter','outer_diameter','conductivity','source','joint_fraction',
                     'hydraulic_joint','local_loss','tool_loss','tools','pipe'},key)
            try:
                for name in ('length','bore_diameter','outer_diameter','conductivity','joint_fraction'):
                    if name in s and (isinstance(s[name],bool) or not isinstance(s[name],(float,int)) or not math.isfinite(s[name])):
                        raise ValueError(f'{name} must be a finite number')
                for name in ('name','source','pipe'):
                    if name in s and not isinstance(s[name],str):
                        raise ValueError(f'{name} must be text')
                joint=_record(HydraulicJoint,s['hydraulic_joint'],key+'.hydraulic_joint') if 'hydraulic_joint' in s else None
                if 'pipe' in s:
                    pipe=_named_pipe(s,joint)
                else:
                    pipe=wg.PipeType(s.get('name',f'segment {i}'),
                        (wg.Layer(s['bore_diameter']/2,s['outer_diameter']/2,s.get('conductivity',wg.K_STEEL)),),
                        s.get('joint_fraction',0.),s.get('source','site-supplied geometry'),joint)
                if not 0 < pipe.r_bore < pipe.r_out or pipe.layers[0].k<=0:
                    raise ValueError('require 0 < bore < OD and positive conductivity')
                segments.append(wg.StringSegment(s['length'],pipe,
                    _record(LocalLoss,s['local_loss'],key+'.local_loss') if 'local_loss' in s else None,
                    _record(ReferenceToolLoss,s['tool_loss'],key+'.tool_loss') if 'tool_loss' in s else None,
                    _tools(s.get('tools',[]),key+'.tools')))
            except (KeyError,TypeError,ValueError) as error:
                raise ValueError(f'{key}: {error}') from None
        values.update(reference=None,segments=tuple(segments))
    if 'hole' in values:
        if not isinstance(values['hole'],list):
            raise ValueError('programme.hole: expected an array of tables')
        holes=[]
        for i,h in enumerate(values['hole']):
            _keys(h,{'md_top','md_bottom','r_wall','layers'},f'programme.hole[{i}]')
            for name in ('md_top','md_bottom','r_wall'):
                if name not in h or isinstance(h[name],bool) or not isinstance(h[name],(float,int)) or not math.isfinite(h[name]):
                    raise ValueError(f'programme.hole[{i}].{name}: expected a finite number')
            if not 0<=h['md_top']<h['md_bottom'] or h['r_wall']<=0:
                raise ValueError(f'programme.hole[{i}]: require increasing depths and positive radius')
            for row in h.get('layers',[]):
                if len(row)!=3 or any(isinstance(x,bool) or not isinstance(x,(float,int)) or not math.isfinite(x) for x in row) or not 0<row[0]<row[1] or row[2]<=0:
                    raise ValueError(f'programme.hole[{i}].layers: require [positive inner radius, larger outer radius, positive conductivity]')
            layers=tuple(wg.Layer(*row) for row in h.get('layers',[]))
            holes.append(wg.HoleInterval(h['md_top'],h['md_bottom'],h['r_wall'],layers))
        values['hole']=tuple(holes)
    if 'surface' not in values and not values.get('segments') and values.get('hydraulics_model','v1.6.0')=='v1.6.0':
        values['surface']=SurfaceLoss.api_case(5)
    if values.get('hydraulics_model')=='v1.5.0':
        values.setdefault('joints',False)
        values.setdefault('tools',False)
    return HydraulicProgramme(**values)
