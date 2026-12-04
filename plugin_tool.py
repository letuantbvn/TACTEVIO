"""Developer CLI: validate or export declarative SDK packages; never installs or executes."""
import argparse
from pathlib import Path
import plugin_sdk as P
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    v=sub.add_parser('validate');v.add_argument('path',type=Path)
    c=sub.add_parser('catalog')
    e=sub.add_parser('export');e.add_argument('id');e.add_argument('path',type=Path)
    args=parser.parse_args()
    try:
        if args.command=='catalog':
            for p in P.catalog():print(p['id'],p['version'],len(p['actions']),P.fingerprint(p))
        elif args.command=='validate':
            p=P.read_package(args.path);print('VALID',p['id'],p['version'],len(p['actions']),P.fingerprint(p))
        else:
            p=next(p for p in P.catalog() if p['id']==args.id);P.write_package(args.path,p);print('EXPORTED',args.path,P.fingerprint(p))
    except (ValueError,OSError,StopIteration) as e:parser.exit(1,'Error: '+str(e)+'\n')
if __name__=='__main__':main()
