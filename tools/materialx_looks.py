"""Resolve bounded, self-contained MaterialX geometry and shader assignments."""
import re

import MaterialX as mx

VISIBILITY=("camera","shadow","secondary")


def names(text):
    return [s for s in re.split(r"[,\s]+",text or "") if s]


def table(tree,kind):
    return {n.get("name"):n for n in tree.findall(kind)}


def token_value(token):
    kind,text=token.get("type"),token.get("value","")
    if not 1<=len(text)<=128 or any(c in text for c in "<>[]{}\n\r\t"):
        raise ValueError("Expected a nonrecursive filename token of 1 to 128 characters")
    if kind=="integer":
        if not re.fullmatch(r"[+-]?[0-9]+",text) or not -(2**31)<=int(text)<2**31:
            raise ValueError("Expected a signed 32-bit integer token")
        text=str(int(text))
    elif kind!="string":
        raise ValueError("Expected a string or integer filename token")
    return kind,text


def filename(template,group,geometry,overrides):
    # Only return a binding label. No path search, file reads or environment
    # expansion. Preserve the reserved UDIM marker for the atlas.
    if not any(c in template for c in "[<"):
        return template
    interface=table(group,"token") if group is not None else {}
    values=dict(geometry)
    def replace(match):
        name=match.group(1) or match.group(2)
        if match.group(1):
            if name not in interface:
                raise ValueError(f"Undeclared interface token [{name}]")
            kind,value=token_value(interface[name])
            if name in overrides:
                changed,value=overrides[name]
                if kind!=changed:
                    raise ValueError(f"Variant token type mismatch for {name}")
            return value
        if name=="UDIM":
            return "<UDIM>"
        if name not in values:
            raise ValueError(f"Missing geometry token <{name}>")
        return values[name][1]
    if len(template)>1024:
        raise ValueError("Filename template too long")
    label=re.sub(r"\[([a-zA-Z_][a-zA-Z_0-9]*)\]|<([a-zA-Z_][a-zA-Z_0-9]*)>",replace,template)
    if len(label)>1024 or any(c in label.replace("<UDIM>","") for c in "<>[]"):
        raise ValueError("Invalid or overlong resolved filename label")
    return label


def verify(tree):
    # Check references before SDK recursion. Cache resolved group memberships
    # so repeated subgroups can't grow an exponentially long expansion.
    looks=table(tree,"look")
    collections=table(tree,"collection")
    groups=table(tree,"lookgroup")
    variants=table(tree,"variantset")

    def resolve(rows,field,leaves=()):
        cache={}

        def walk(key,path):
            if key in leaves:
                return {key}
            if key in path or key not in rows or len(path)>=32:
                raise ValueError(f"Invalid, cyclic or excessively deep {field} at {key}")
            if key not in cache:
                targets=names(rows[key].get(field))
                if len(targets)!=len(set(targets)):
                    raise ValueError(f"Duplicate reference in {key}")
                cache[key]=set()
                for target in targets:
                    cache[key].update(walk(target,path+[key]))
            return cache[key]
        for name in rows:
            walk(name,[])
        return cache

    resolve(looks,"inherit")
    resolve(collections,"includecollection")
    members=resolve(groups,"looks",looks)
    for key,group in groups.items():
        if "default" in group.attrib and group.get("default") not in members[key]:
            raise ValueError("Look group default must belong to the group")
    for entry in tree.findall("geominfo"):
        if "collection" in entry.attrib and entry.get("collection") not in collections:
            raise ValueError("Unknown geometry token collection")
    for item in tree.iter("variantassign"):
        group=variants.get(item.get("variantset"))
        if group is None or not any(v.get("name")==item.get("variant") for v in group):
            raise ValueError("Unknown variant assignment")
    return members


def describe(tree):
    return dict(terminals=list(table(tree,"surfacematerial")),
                collections=[n.attrib for n in tree.findall("collection")],
                interface_tokens={g.get("name"):[t.attrib for t in g.findall("token")]
                                  for g in tree.findall("nodegraph") if g.findall("token")},
                geometry_tokens=[dict(**g.attrib,tokens=[t.attrib for t in g]) for g in tree.findall("geominfo")],
                token_defaults=[t.attrib for t in tree.findall("tokendefault")],
                variant_tokens={key:{v.get("name"):[t.attrib for t in v.findall("token")] for v in group}
                                for key,group in table(tree,"variantset").items() if group.findall("variant/token")},
                looks={key:[a.attrib for a in look.findall("materialassign")] for key,look in table(tree,"look").items()},
                visibility={key:[v.attrib for v in look.findall("visibility")]
                            for key,look in table(tree,"look").items() if look.findall("visibility")},
                shader_parents={n.get("name"):n.get("inherit") for n in tree
                                if n.tag!="look" and "inherit" in n.attrib},
                inherits={key:n.get("inherit") for key,n in table(tree,"look").items() if "inherit" in n.attrib},
                look_groups={key:dict(looks=sorted(items),default=table(tree,"lookgroup")[key].get("default"))
                             for key,items in verify(tree).items()},
                variant_sets={key:dict(nodes=names(group.get("node")),definitions=names(group.get("nodedef")),
                                       variants={v.get("name"):[p.attrib for p in v.findall("input")] for v in group})
                              for key,group in table(tree,"variantset").items()},
                variant_assignments=[dict(look=key,assignment=scope.get("name") if scope!=look else None,
                                          **item.attrib) for key,look in table(tree,"look").items()
                                     for scope in [look,*look.findall("materialassign")]
                                     for item in scope.findall("variantassign")])


def plan(tree,request,paths,visibility):
    looks=table(tree,"look")
    collections=table(tree,"collection")
    sets=table(tree,"variantset")
    name=request["look"]
    if name in table(tree,"lookgroup"):
        name=table(tree,"lookgroup")[name].get("default")
    if name not in looks:
        raise ValueError("Choose a look or a group with an explicit default")
    chain=[]
    while name:
        chain.append(looks[name])
        name=looks[name].get("inherit")
    chain.reverse()
    order=request.get("assignment_order","reject")
    if order not in ("reject","materialx"):
        raise ValueError("Unknown assignment order")

    def specificity(geom,path):
        return max((len(g.strip("/").split("/")) if g!="/" else 0
                    for g in names(geom) if mx.geomStringsMatch(g,path,True)),default=-1)

    scores={}
    def collection_score(key,path):
        if key not in collections:
            raise ValueError(f"Missing collection {key}")
        if (key,path) not in scores:
            node=collections[key]
            best=-1
            if specificity(node.get("excludegeom"),path)<0:
                best=specificity(node.get("includegeom"),path)
                for sub in names(node.get("includecollection")):
                    best=max(best,collection_score(sub,path))
            scores[key,path]=best
        return scores[key,path]

    def geometry_tokens(path):
        values={name:token_value(t) for name,t in table(tree,"tokendefault").items()}
        ranks={}
        for entry in tree.findall("geominfo"):
            rank=(collection_score(entry.get("collection"),path) if "collection" in entry.attrib
                  else specificity(entry.get("geom"),path))
            if rank<0:
                continue
            for token in entry:
                name=token.get("name")
                pair=token_value(token)
                if name in values and values[name][0]!=pair[0]:
                    raise ValueError(f"Conflicting geometry token types at {path}/{name}")
                if rank==ranks.get(name) and values[name]!=pair:
                    raise ValueError(f"Ambiguous geometry token at {path}/{name}")
                if rank>ranks.get(name,-1):
                    ranks[name]=rank
                    values[name]=pair
        return tuple(sorted(values.items()))

    def assigned(scope):
        return [(a.get("variantset"),a.get("variant")) for a in scope.findall("variantassign")]

    selectors=[(v["set"],v["variant"]) for v in request.get("variants",[])]
    if len(selectors)>32 or len({s for s,_ in selectors})!=len(selectors):
        raise ValueError("Select at most one variant per set, up to 32 sets")
    global_variants=[]
    winners={}
    # Apply to the entire viewer class. An untyped assignment has
    # precedence over a class-specific one, even in a derived look.
    choices={}
    for level,look in enumerate(chain):
        for item in look.findall("visibility"):
            kind=item.get("vistype")
            hits=0
            for i,path in enumerate(paths):
                rank=(collection_score(item.get("collection"),path) if "collection" in item.attrib
                      else specificity(item.get("geom"),path))
                if rank<0:
                    continue
                hits+=1
                values=choices.setdefault(i,{})
                for k in (kind,) if kind else VISIBILITY:
                    if k not in values or not kind or values[k].get("vistype"):
                        values[k]=item
            if not hits:
                raise ValueError(f"No instances match visibility {item.get('name')}")
        global_variants.extend(assigned(look))
        seen=set()
        for item in look.findall("materialassign"):
            hits=0
            for i,path in enumerate(paths):
                rank=(collection_score(item.get("collection"),path) if "collection" in item.attrib
                      else specificity(item.get("geom"),path))
                if rank<0:
                    continue
                hits+=1
                if i in seen and order=="reject":
                    raise ValueError(f"Overlapping assignments at {path}")
                seen.add(i)
                # Deeper geometry paths win first. Ties use the child look,
                # then the last declaration in document order.
                if i not in winners or rank>=winners[i][0]:
                    winners[i]=(rank,level,item)
            if not hits:
                raise ValueError(f"No instances match {item.get('name')}")
    for i,values in choices.items():
        visibility[i]={k:v.get("visible","true")=="true" for k,v in values.items()}
    if not winners and selectors:
        raise ValueError("Variant selections require material assignments")
    for i,(_,level,item) in winners.items():
        pairs=global_variants+selectors+assigned(item)
        # A set has one active variant. Re-selecting it moves it to the
        # current position, including when overridden in a materialassign.
        active={}
        for key,value in pairs:
            if key not in sets or value not in table(sets[key],"variant"):
                raise ValueError(f"Unknown variant {key}={value}")
            active.pop(key,None)
            active[key]=value
        yield i,chain[level].get("name"),item.get("material"),tuple(active.items()),geometry_tokens(paths[i])


def overrides(tree,selections):
    sets=table(tree,"variantset")
    for key,name in selections:
        group=sets[key]
        yield names(group.get("node")),names(group.get("nodedef")),table(group,"variant")[name]
