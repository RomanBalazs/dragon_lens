"""Portable bootstrap: set all application write paths before loading Qt."""
import os
import sys

if not getattr(sys,'frozen',False):
    project_home=os.path.dirname(os.path.abspath(__file__))
    sys.pycache_prefix=os.path.join(project_home,'.tools','pycache')
    os.environ.setdefault('DRAGONLENS_HOME',project_home)

if __name__=='__main__':
    try:
        from dragonlens.main import main
        sys.exit(main())
    except Exception:
        import traceback
        root=os.path.dirname(sys.executable) if getattr(sys,'frozen',False) else project_home
        os.makedirs(os.path.join(root,'logs'),exist_ok=True)
        with open(os.path.join(root,'logs','bootstrap-error.log'),'w',encoding='utf-8') as error_file:
            error_file.write(traceback.format_exc())
        if sys.stderr is not None: traceback.print_exc()
        sys.exit(1)
