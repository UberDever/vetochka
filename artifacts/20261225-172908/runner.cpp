// Fast step counter for closed v0 code from the Python seed. Inputs have
// already gone through term_parse. Only fruit_eq and terminate remain.
// Preserve structural reads and lexical keys for inspected subtrees.
#include <algorithm>
#include <chrono>
#include <iostream>
#include <stdexcept>
#include <vector>

using namespace std;
enum Op { Leaf, Fruit, Pair, Ref, Bind, Call, Unary, Binary, Triage, Equal, Stop };
struct Term { int op,a,b,c,tree; };
struct Value { int term, env; };
struct Env { Value value; int next,key; };
struct Frame { int body, env, key; };
vector<Term> terms;
vector<Env> heap;
vector<Value> roots;
vector<Frame> frames;
int no, fn_tag;
long long steps;
int depth;

int push(Value v,int e,int key) {
    heap.push_back({v,e,key});
    return int(heap.size())-1;
}

// Environments are immutable. Only the suffix allocated by this invocation
// can refer to new cells. Copy reachable cells using an explicit worklist.
void collect(int base, Value &active) {
    vector<Env> live;
    auto move_env = [&](int &e) {
        if (e < base) return;
        auto &old = heap[e];
        if (old.next >= 0) {
            live.push_back(old);
            old.next = -(base + int(live.size()) - 1);
        }
        e = -old.next;
    };
    move_env(active.env);
    for (auto &frame : frames) move_env(frame.env);
    for (size_t i=0; i<live.size(); ++i) {
        Env cell = live[i];
        move_env(cell.value.env);
        move_env(cell.next);
        live[i] = cell;
    }
    heap.resize(base);
    heap.insert(heap.end(),live.begin(),live.end());
}

Value close_term(int t, int env) {
    auto x = terms[t];
    if (x.op == Ref) {
        // A structural read can skip an uncalled parameter. The heap is
        // a linked list, so check the key as we walk toward the capture.
        while (env && heap[env].key != x.a) env = heap[env].next;
        if (!env) return {x.tree,0};
        return heap[env].value;
    }
    return {t, x.op<=Fruit ? 0 : env};
}
Value field(Value v, bool right) {
    auto t = terms[v.term];
    if (t.tree) t = terms[t.tree];
    if (t.op != Pair) throw runtime_error("expected pair");
    return close_term(right ? t.b : t.a,v.env);
}
Value apply(Value f,Value v) {
    auto op = terms[f.term];
    if (op.op == Equal) {
        int a=field(v,false).term, b=field(v,true).term;
        if (terms[a].op!=Fruit || terms[b].op!=Fruit) throw runtime_error("fruit_eq");
        return {a==b ? 0 : no,0};
    }
    if (op.op == Stop) throw runtime_error("terminate, fruit id " + to_string(v.term));
    if (op.op == Triage) {
        auto k = terms[v.term].op;
        f = close_term(k==Leaf ? op.a : k==Fruit ? op.c : op.b, f.env);
        op = terms[f.term];
        if (op.op == Binary) {
            int env = push(field(v,true),f.env,op.c);
            return close_term(op.a,push(field(v,false),env,op.b));
        }
    }
    if (op.op != Unary) throw runtime_error("expected function");
    return close_term(op.a,push(v,f.env,op.b));
}
Value invoke(Value proc, Value arg) {
    const int base = heap.size();
    size_t threshold = base + (1<<20);
    Value active = apply(apply(roots[0],proc),arg);
    steps = depth = 0;
    for (;;) {
        if (heap.size() >= threshold) {
            collect(base, active);
            threshold = heap.size() + max<size_t>(1<<20,heap.size()-base);
        }
        ++steps;
        auto op = terms[active.term];
        int e = active.env;
        if (op.op == Bind) {
            frames.push_back({op.b,e,op.c});
            depth = max(depth,int(frames.size()));
            active = close_term(op.a,e);
            continue;
        }
        if (op.op == Call)
            active = apply(close_term(op.a,e),close_term(op.b,e));
        else if (op.op == Ref)
            active = close_term(active.term,e);
        if (frames.empty()) break;
        auto frame = frames.back();
        frames.pop_back();
        active = {frame.body,push(active,frame.env,frame.key)};
    }
    collect(base,active);
    return active;
}

// Return the entire guest result in prefix order for checking in Python.
void data(Value v) {
    auto op = terms[v.term].op;
    if (op == Leaf || op == Fruit) { cout << ' ' << v.term; return; }
    if (field(v,false).term != 0) throw runtime_error("non-data result");
    auto fields = field(v,true);
    cout << " -1";
    data(field(fields,false));
    data(field(fields,true));
}
int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int nt,ne,nr;
    if (!(cin>>nt>>ne>>nr>>no>>fn_tag)) return 1;
    terms.resize(nt); heap.resize(ne); roots.resize(nr);
    for (auto &t:terms) cin>>t.op>>t.a>>t.b>>t.c>>t.tree;
    for (auto &h:heap) cin>>h.value.term>>h.value.env>>h.next>>h.key;
    for (auto &v:roots) cin>>v.term>>v.env;
    string cmd;
    int i,j;
    while (cin>>cmd>>i) {
        Value v = roots.at(i);
        if (cmd=="invoke") {
            cin>>j;
            auto start = chrono::steady_clock::now();
            auto result = invoke(v,roots.at(j));
            double seconds = chrono::duration<double>(chrono::steady_clock::now()-start).count();
            cout << roots.size() << ' ' << steps << ' ' << depth << ' ' << seconds << endl;
            roots.push_back(result);
        } else if (cmd=="fn") {
            if (field(v,false).term!=fn_tag) throw runtime_error("expected .fn");
            cout << roots.size() << endl;
            roots.push_back(field(v,true));
        } else if (cmd=="data") {
            data(v);
            cout << endl;
        } else return 1;
    }
}
